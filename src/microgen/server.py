"""HTTP + WebSocket server for the interface (D21, D22).

The server is the only place where the model and the algorithm run; the interface only
draws what it receives.

* ``GET  /api/scenarios`` and ``/api/scenarios/{name}``: available scenarios.
* ``GET  /api/runs`` and ``/api/runs/{run_id}``: saved runs (``microgen-run`` files) for
  the replay mode.
* ``GET  /api/runs/{run_id}/plan?gen=G&index=I``: full detail of one plan of a saved run.
  Earlier generations are rebuilt by re-running with the stored inputs (D30).
* ``WS   /ws/live``: live mode. The client sends ``{"action": "start", "scenario": ...,
  "config": {...}}`` and receives one ``generation`` message per generation; it can send
  ``pause``, ``resume``, ``step``, ``speed`` (delay in ms), ``plan`` (detail of one
  individual of the current generation) and ``stop``.

Run ids and scenario names are checked against what exists on disk: the client never
chooses a file path. Bind to 127.0.0.1 (the default of ``microgen serve``).
"""

from __future__ import annotations

import asyncio
import re
from collections import OrderedDict
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import numpy as np
from fastapi import FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from microgen import __version__
from microgen.baselines import random_search, simple_rule_plan
from microgen.evaluator import Evaluator
from microgen.experiment import RANDOM_SEED_OFFSET
from microgen.metrics import Reference
from microgen.nsga2 import NSGA2, Generation, NSGA2Config
from microgen.runlog import generation_record, load_run
from microgen.scenario import (
    SCENARIOS_DIR,
    Scenario,
    available_scenarios,
    from_dict,
    load_scenario,
)

RUN_ID = re.compile(r"^[A-Za-z0-9_.+=-]{1,120}$")
LIMITS = {"pop_size": (4, 1000), "generations": (0, 5000)}
CONFIG_KEYS = set(NSGA2Config.__dataclass_fields__)
REPLAY_CACHE_SIZE = 2
BASELINE_FRONT_EVERY = 5


def _plan_detail(ev: Evaluator, x: np.ndarray) -> dict[str, Any]:
    plan = ev.decode(x)
    d = ev.detail(plan)
    sc = ev.scenario
    d["services"] = [s.name for s in sc.services]
    d["servers"] = [s.name for s in sc.servers]
    d["genes"] = [float(v) for v in np.asarray(x).ravel()]
    F = np.array([[d["cost"], d["latency_ms"], d["unavailability"]]])
    viol = np.array([d["violation"]])
    d["aptitud"] = float(Reference.for_evaluator(ev).aptitud(F, viol)[0])
    return d


def _scenario_summary(sc: Scenario) -> dict[str, Any]:
    return {"name": sc.name, "services": sc.S, "servers": sc.M, "genes": sc.n_genes}


def _parse_config(raw: Any) -> NSGA2Config:
    if not isinstance(raw, dict):
        raise ValueError("config debe ser un objeto")
    unknown = set(raw) - CONFIG_KEYS
    if unknown:
        raise ValueError(f"parámetros desconocidos: {sorted(unknown)}")
    for key, (lo, hi) in LIMITS.items():
        if key in raw and not (isinstance(raw[key], int) and lo <= raw[key] <= hi):
            raise ValueError(f"{key} debe ser un entero entre {lo} y {hi}")
    return NSGA2Config(**raw)


class RunStore:
    """Saved runs in a directory, plus a small cache of rebuilt populations."""

    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self._cache: OrderedDict[str, list[np.ndarray]] = OrderedDict()
        self._baselines: dict[str, dict[str, Any]] = {}

    def path(self, run_id: str) -> Path:
        if not RUN_ID.match(run_id):
            raise HTTPException(400, "identificador de corrida inválido")
        p = self.directory / f"{run_id}.json"
        if not p.is_file():
            raise HTTPException(404, "no existe esa corrida")
        return p

    def summaries(self) -> list[dict[str, Any]]:
        out = []
        if self.directory.is_dir():
            for p in sorted(self.directory.glob("*.json")):
                try:
                    doc = load_run(p)
                except (ValueError, OSError):
                    continue
                m = doc["meta"]
                out.append(
                    {
                        "id": p.stem,
                        "scenario": m["scenario"]["name"],
                        "generations": m["generations"],
                        "evaluations": m["evaluations"],
                        "seed": m["config"]["seed"],
                        "created_utc": m["created_utc"],
                    }
                )
        return out

    def baseline(self, run_id: str, doc: dict[str, Any]) -> dict[str, Any]:
        """Random search with the run's budget and sampler (seed 10000 + run seed), with its
        archive after each generation's worth of evaluations (for the comparison tab)."""
        if run_id in self._baselines:
            return self._baselines[run_id]
        sc = from_dict(doc["meta"]["scenario"])
        ev = Evaluator(sc)
        cfg = doc["meta"]["config"]
        pop = int(cfg["pop_size"])
        _, snaps = random_search(
            ev,
            int(doc["meta"]["evaluations"]),
            RANDOM_SEED_OFFSET + int(cfg["seed"]),
            checkpoints=pop,
            sampling=str(cfg.get("sampling", "varied")),
        )
        ref = Reference.for_evaluator(ev)
        out = {
            "hv2d": [ref.hv2d(s.F) for s in snaps],
            "hv3d": [ref.hv3d(s.F) for s in snaps],
            "fronts": [
                {"gen": g, "F": snaps[g].F.round(6).tolist()}
                for g in range(0, len(snaps), BASELINE_FRONT_EVERY)
            ],
        }
        self._baselines[run_id] = out
        return out

    def populations(self, run_id: str, doc: dict[str, Any]) -> list[np.ndarray]:
        """Genes of every generation, rebuilt from the stored scenario, config and seed."""
        if run_id in self._cache:
            self._cache.move_to_end(run_id)
            return self._cache[run_id]
        sc = from_dict(doc["meta"]["scenario"])
        config = NSGA2Config(**doc["meta"]["config"])
        pops = []
        for gen in NSGA2(Evaluator(sc), config).iterate():
            pops.append(gen.X.astype(np.float64))
            if gen.index == doc["meta"]["generations"]:
                break
        last_stored = np.array(doc["final"]["X"])
        if len(pops) != len(doc["generations"]) or not np.array_equal(pops[-1], last_stored):
            raise HTTPException(409, "la corrida se hizo con otra versión del algoritmo")
        self._cache[run_id] = pops
        while len(self._cache) > REPLAY_CACHE_SIZE:
            self._cache.popitem(last=False)
        return pops


def create_app(
    runs_dir: str | Path = "results/runs", static_dir: str | Path | None = None
) -> FastAPI:
    app = FastAPI(title="MicroGen", version=__version__)
    store = RunStore(Path(runs_dir))

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    @app.get("/api/scenarios")
    def scenarios() -> list[dict[str, Any]]:
        return [_scenario_summary(load_scenario(n)) for n in available_scenarios()]

    @app.get("/api/scenarios/{name}")
    def scenario(name: str) -> dict[str, Any]:
        if name not in available_scenarios():
            raise HTTPException(404, "no existe ese escenario")
        sc = load_scenario(SCENARIOS_DIR / f"{name}.yaml")
        ev = Evaluator(sc)
        plan = simple_rule_plan(ev)
        rule = ev.evaluate(plan)
        ref = Reference.for_evaluator(ev)
        return sc.to_dict() | {
            "rule": {
                "F": rule.F[0].tolist(),
                "feasible": bool(rule.feasible[0]),
                "detail": _plan_detail(ev, ev.encode(plan)),
            },
            "reference": {"ideal": ref.ideal.tolist(), "nadir": ref.nadir.tolist()},
            "aptitud": ref.aptitud_params(),
        }

    @app.get("/api/runs")
    def runs() -> list[dict[str, Any]]:
        return store.summaries()

    @app.get("/api/runs/{run_id}")
    def run(run_id: str) -> FileResponse:
        return FileResponse(store.path(run_id), media_type="application/json")

    @app.get("/api/runs/{run_id}/plan")
    def run_plan(run_id: str, gen: int = Query(ge=0), index: int = Query(ge=0)) -> dict[str, Any]:
        doc = load_run(store.path(run_id))
        if gen >= len(doc["generations"]):
            raise HTTPException(404, "no existe esa generación")
        pops = store.populations(run_id, doc)
        if index >= len(pops[gen]):
            raise HTTPException(404, "no existe ese individuo")
        ev = Evaluator(from_dict(doc["meta"]["scenario"]))
        return _plan_detail(ev, pops[gen][index]) | {"gen": gen, "index": index}

    @app.get("/api/runs/{run_id}/baseline")
    def run_baseline(run_id: str) -> dict[str, Any]:
        doc = load_run(store.path(run_id))
        return store.baseline(run_id, doc)

    @app.websocket("/ws/live")
    async def live(ws: WebSocket) -> None:
        await ws.accept()
        session = LiveSession(ws)
        try:
            await session.serve()
        except WebSocketDisconnect:
            return

    if static_dir is not None and Path(static_dir).is_dir():
        app.mount("/", StaticFiles(directory=static_dir, html=True), name="app")
    return app


class LiveSession:
    """One live run driven by one WebSocket client."""

    def __init__(self, ws: WebSocket) -> None:
        self.ws = ws
        self.iterator: Iterator[Generation] | None = None
        self.current: Generation | None = None
        self.evaluator: Evaluator | None = None
        self.reference: Reference | None = None
        self.paused = False
        self.delay = 0.05
        self.config: NSGA2Config | None = None

    async def error(self, message: str) -> None:
        await self.ws.send_json({"type": "error", "message": message})

    async def handle(self, msg: Any) -> None:
        if not isinstance(msg, dict):
            await self.error("mensaje inválido")
            return
        action = msg.get("action")
        if action == "start":
            name = msg.get("scenario")
            if name not in available_scenarios():
                await self.error("no existe ese escenario")
                return
            try:
                self.config = _parse_config(msg.get("config", {}))
            except (ValueError, TypeError) as exc:
                await self.error(str(exc))
                return
            sc = load_scenario(SCENARIOS_DIR / f"{name}.yaml")
            self.evaluator = Evaluator(sc)
            self.reference = Reference.for_evaluator(self.evaluator)
            self.iterator = NSGA2(self.evaluator, self.config).iterate()
            self.paused = bool(msg.get("paused", False))
            await self.ws.send_json(
                {
                    "type": "started",
                    "scenario": sc.to_dict(),
                    "config": self.config.to_dict(),
                    "aptitud": self.reference.aptitud_params(),
                }
            )
        elif action == "pause":
            self.paused = True
        elif action == "resume":
            self.paused = False
        elif action == "step":
            self.paused = True
            await self.advance()
        elif action == "speed":
            delay = msg.get("delay_ms")
            if not isinstance(delay, int | float) or not 0 <= delay <= 5000:
                await self.error("delay_ms debe estar entre 0 y 5000")
                return
            self.delay = float(delay) / 1000.0
        elif action == "plan":
            idx = msg.get("index")
            if self.current is None or self.evaluator is None:
                await self.error("no hay una corrida en curso")
            elif not isinstance(idx, int) or not 0 <= idx < len(self.current.X):
                await self.error("índice fuera de rango")
            else:
                detail = _plan_detail(self.evaluator, self.current.X[idx])
                await self.ws.send_json(
                    {"type": "plan", "gen": self.current.index, "index": idx} | detail
                )
        elif action == "stop":
            self.iterator = None
            await self.ws.send_json({"type": "stopped"})
        else:
            await self.error("acción desconocida")

    async def advance(self) -> bool:
        if self.iterator is None:
            return False
        gen = await asyncio.to_thread(next, self.iterator, None)
        if gen is None:
            self.iterator = None
            await self.ws.send_json({"type": "finished"})
            return False
        self.current = gen
        await self.ws.send_json({"type": "generation"} | generation_record(gen, self.reference))
        return True

    async def serve(self) -> None:
        while True:
            running = self.iterator is not None and not self.paused
            try:
                msg = await asyncio.wait_for(
                    self.ws.receive_json(), timeout=self.delay if running else None
                )
                await self.handle(msg)
            except TimeoutError:
                await self.advance()
            except ValueError:
                await self.error("mensaje inválido")
