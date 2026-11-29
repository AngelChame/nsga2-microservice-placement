import json

import numpy as np
import pytest

from microgen.bruteforce import GridEvaluator, exact_front, match_rate
from microgen.cli import main
from microgen.experiment import ExperimentSpec, apply_overrides, run_experiment
from microgen.generator import generate, write_scenario
from microgen.metrics import nondominated_mask
from microgen.nsga2 import NSGA2, NSGA2Config
from microgen.scenario import load_scenario


# ----------------------------------------------------------------- generator
def test_generator_is_deterministic_and_extends_the_base(tmp_path):
    a = generate("g", 12, 8, seed=2026)
    assert a == generate("g", 12, 8, seed=2026)
    assert a != generate("g", 12, 8, seed=2027)
    base = load_scenario("base_6x4")
    assert [s["name"] for s in a["services"][:6]] == [s.name for s in base.services]
    assert all(p["kind"] == "supuesto" for p in a["provenance"].values())
    sc = load_scenario(write_scenario(a, tmp_path / "g.yaml"))
    assert (sc.S, sc.M, sc.n_genes) == (12, 8, 288)


def test_committed_large_scenarios_match_their_seed():
    """The YAML files in the repo are exactly what the generator produces."""
    official = load_scenario("grande_12x8")
    assert official.to_dict()["services"] == generate("x", 12, 8, seed=2026)["services"]
    for s in range(1, 6):
        sc = load_scenario(f"escenarios/robustez/grande_12x8_r{s}.yaml")
        assert sc.to_dict()["servers"] == generate("x", 12, 8, seed=s)["servers"]


def test_overrides():
    sc = apply_overrides(load_scenario("base_6x4"), {"network_latency_ms": 4})
    assert sc.network_latency_ms == 4 and "network_latency_ms=4" in sc.name
    with pytest.raises(ValueError):
        apply_overrides(sc, {"nope": 1})


# ---------------------------------------------------------------- brute force
@pytest.fixture(scope="module")
def grid():
    ev = GridEvaluator(load_scenario("reducido_3x2"))
    return ev, exact_front(ev)


def test_grid_size_and_exact_front(grid):
    ev, ex = grid
    assert ev.plan_count() == 56**3 == ex.plans_evaluated
    assert 0 < len(ex.F) < ex.feasible
    assert nondominated_mask(ex.F).all()


def test_grid_decoding_stays_on_the_grid(grid):
    ev, _ = grid
    p = ev.decode(np.random.default_rng(0).random((50, ev.n_genes)))
    used = np.where(p.exist, p.cpu, 0.5)
    assert np.isin(np.round(used, 9), ev.cpu_levels).all()


def test_ga_finds_exact_front_points(grid):
    ev, ex = grid
    last = NSGA2(ev, NSGA2Config(pop_size=100, generations=150, seed=1)).run()[-1]
    F = np.unique(last.F[last.front_mask], axis=0)
    # every GA front point lies on the grid, so none can beat the exact front
    le = (F[:, None, :] <= ex.F[None, :, :]).all(axis=2)
    lt = (F[:, None, :] < ex.F[None, :, :]).any(axis=2)
    assert not (le & lt).any()
    assert match_rate(F, ex.F) > 0.3


def test_grid_needs_two_servers():
    with pytest.raises(ValueError):
        GridEvaluator(load_scenario("base_6x4"))


# ----------------------------------------------------------------- experiment
def test_experiment_compare_and_validation(tmp_path, capsys):
    spec = tmp_path / "e.yaml"
    spec.write_text(
        "name: t\nscenarios: [base_6x4]\nseeds: 6\n"
        "configs:\n  - {label: a, pop_size: 30, generations: 20}\n",
        encoding="utf-8",
    )
    res = run_experiment(ExperimentSpec.load(spec))
    g = res["groups"][0]
    assert len(g["runs"]) == 6 and g["rule"]["feasible"]
    s = g["summary"]
    assert s["ga"]["hv3d"]["mean"] > 0
    assert "hv3d" in s["wilcoxon"] and 0 <= s["wilcoxon"]["hv3d"]["p_value"] <= 1
    assert len(s["hv3d_curve"]["mean"]) == 20 // 5 + 1
    val = tmp_path / "v.yaml"
    val.write_text(
        "name: v\nkind: validation\nscenarios: [reducido_3x2]\nseeds: 2\n"
        "configs:\n  - {pop_size: 40, generations: 10}\n",
        encoding="utf-8",
    )
    out = tmp_path / "out"
    assert main(["experiment", str(spec), str(val), "--seeds", "6", "--out-dir", str(out)]) == 0
    assert "Wilcoxon" in capsys.readouterr().out
    v = json.loads((out / "v.json").read_text(encoding="utf-8"))
    assert v["groups"][0]["validation"]["exact_front_size"] > 0


def test_invalid_experiment_kind(tmp_path):
    p = tmp_path / "x.yaml"
    p.write_text("name: x\nkind: magic\nscenarios: [base_6x4]\n", encoding="utf-8")
    with pytest.raises(ValueError):
        ExperimentSpec.load(p)
