import numpy as np
import pytest
from fastapi.testclient import TestClient

from microgen.evaluator import Evaluator
from microgen.nsga2 import NSGA2, NSGA2Config
from microgen.runlog import RunRecorder, save_run
from microgen.server import create_app

CFG = NSGA2Config(pop_size=16, generations=6, seed=3)


@pytest.fixture()
def client(tmp_path, base):
    rec = RunRecorder(base, CFG.to_dict())
    gens = list(rec.record(NSGA2(Evaluator(base), CFG).iterate()))
    save_run(rec.document(), tmp_path / "runs" / "demo_s3.json")
    app = create_app(tmp_path / "runs")
    with TestClient(app) as c:
        c.gens = gens
        yield c


def test_health_and_scenarios(client):
    assert client.get("/api/health").json()["status"] == "ok"
    names = [s["name"] for s in client.get("/api/scenarios").json()]
    assert "base_6x4" in names and "grande_12x8" in names
    sc = client.get("/api/scenarios/base_6x4").json()
    assert sc["rule"]["feasible"] and len(sc["services"]) == 6
    assert client.get("/api/scenarios/no_existe").status_code == 404


def test_runs_and_replay_plan(client):
    runs = client.get("/api/runs").json()
    assert runs == [
        {
            "id": "demo_s3",
            "scenario": "base_6x4",
            "generations": 6,
            "evaluations": 16 * 7,
            "seed": 3,
            "created_utc": runs[0]["created_utc"],
        }
    ]
    doc = client.get("/api/runs/demo_s3").json()
    assert len(doc["generations"]) == 7
    # a plan of an earlier generation is rebuilt and matches the stored objectives
    for gen in (0, 3, 6):
        d = client.get("/api/runs/demo_s3/plan", params={"gen": gen, "index": 5}).json()
        f = client.gens[gen].F[5]
        assert d["cost"] == pytest.approx(f[0]) and d["latency_ms"] == pytest.approx(f[1])
        assert d["services"][0] == "Frontend" and len(d["servers"]) == 4


def test_plan_genes_rule_detail_and_baseline(client, base):
    d = client.get("/api/runs/demo_s3/plan", params={"gen": 6, "index": 0}).json()
    np.testing.assert_allclose(d["genes"], client.gens[6].X[0])
    rule = client.get("/api/scenarios/base_6x4").json()["rule"]
    assert rule["detail"]["cost"] == pytest.approx(rule["F"][0])
    assert len(rule["detail"]["replicas"]) == 12
    # la aptitud producto viaja con cada plan; un plan válido tiene aptitud > 0
    assert rule["detail"]["aptitud"] > 0
    # escalas por defecto de la aptitud, para los controles de la interfaz
    apt = client.get("/api/scenarios/base_6x4").json()["aptitud"]
    assert apt["cost_ref"] == pytest.approx(54.4) and apt["availability"] == "nueves"
    assert d["aptitud"] >= 0
    b = client.get("/api/runs/demo_s3/baseline").json()
    assert len(b["hv3d"]) == 7 and b["hv3d"] == sorted(b["hv3d"])  # archive only grows
    assert [f["gen"] for f in b["fronts"]] == [0, 5]


def test_run_ids_cannot_escape_the_directory(client):
    assert client.get("/api/runs/..%2F..%2Fpyproject").status_code in (400, 404)
    assert client.get("/api/runs/no_existe").status_code == 404
    assert client.get("/api/runs/demo_s3/plan", params={"gen": 99, "index": 0}).status_code == 404
    assert client.get("/api/runs/demo_s3/plan", params={"gen": 0, "index": 99}).status_code == 404


def test_live_websocket(client):
    with client.websocket_connect("/ws/live") as ws:
        ws.send_json({"action": "start", "scenario": "base_6x4", "config": {"pop_size": 2}})
        assert ws.receive_json()["type"] == "error"  # pop_size below the limit
        ws.send_json({"action": "start", "scenario": "../secretos", "config": {}})
        assert ws.receive_json()["type"] == "error"
        ws.send_json(
            {
                "action": "start",
                "scenario": "base_6x4",
                "config": {"pop_size": 12, "generations": 4, "seed": 2},
                "paused": True,
            }
        )
        assert ws.receive_json()["type"] == "started"
        ws.send_json({"action": "step"})
        g0 = ws.receive_json()
        assert g0["type"] == "generation" and g0["gen"] == 0 and len(g0["F"]) == 12
        ws.send_json({"action": "plan", "index": 0})
        plan = ws.receive_json()
        assert plan["type"] == "plan" and plan["cost"] == pytest.approx(g0["F"][0][0], rel=1e-6)
        ws.send_json({"action": "speed", "delay_ms": 0})
        ws.send_json({"action": "resume"})
        seen = [g0["gen"]]
        while True:
            m = ws.receive_json()
            if m["type"] == "finished":
                break
            seen.append(m["gen"])
        assert seen == [0, 1, 2, 3, 4]
        ws.send_json({"action": "bogus"})
        assert ws.receive_json()["type"] == "error"


def test_live_matches_offline_run(client, base):
    """The live stream is the same deterministic run as the library."""
    offline = NSGA2(Evaluator(base), NSGA2Config(pop_size=10, generations=3, seed=9)).run()
    with client.websocket_connect("/ws/live") as ws:
        ws.send_json(
            {
                "action": "start",
                "scenario": "base_6x4",
                "config": {"pop_size": 10, "generations": 3, "seed": 9},
            }
        )
        assert ws.receive_json()["type"] == "started"
        msgs = [ws.receive_json() for _ in range(4)]
    for m, g in zip(msgs, offline, strict=True):
        np.testing.assert_allclose(np.array(m["F"], dtype=float), g.F, rtol=1e-6)
