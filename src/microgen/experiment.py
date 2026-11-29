"""Multi-seed experiments (D17): NSGA-II against random search with the same budget.

An experiment file (``experiments/*.yaml``) names the scenarios, the number of seeds and
one or more NSGA-II configurations; optional ``overrides`` change scenario parameters (for
sensitivity studies). Results go to ``results/experiments/<name>.json``.

Seeds are paired: seed ``s`` drives the NSGA-II and seed ``10000 + s`` the random search,
so the Wilcoxon signed-rank test compares the two methods run by run.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import numpy as np
import yaml
from scipy.stats import wilcoxon

from microgen.baselines import random_search, simple_rule_plan
from microgen.bruteforce import GridEvaluator, exact_front, match_rate
from microgen.evaluator import Evaluator
from microgen.metrics import Reference, coverage
from microgen.nsga2 import NSGA2, NSGA2Config
from microgen.scenario import Scenario, from_dict, load_scenario

RANDOM_SEED_OFFSET = 10_000
CURVE_EVERY = 5
METRICS = ("hv2d", "hv3d", "front", "best_cost", "best_latency_ms", "best_nines", "seconds")


@dataclass(frozen=True)
class ExperimentSpec:
    name: str
    kind: str  # "compare" or "validation"
    scenarios: list[str]
    seeds: int
    configs: list[dict[str, Any]]
    overrides: dict[str, float] = field(default_factory=dict)
    description: str = ""

    @classmethod
    def load(cls, path: str | Path) -> ExperimentSpec:
        with Path(path).open(encoding="utf-8") as fh:
            d = yaml.safe_load(fh)
        kind = d.get("kind", "compare")
        if kind not in ("compare", "validation"):
            raise ValueError(f"{path}: kind debe ser compare o validation")
        configs = d.get("configs") or [{}]
        for c in configs:
            NSGA2Config(**{k: v for k, v in c.items() if k != "label"})  # validate early
        return cls(
            name=str(d["name"]),
            kind=kind,
            scenarios=list(d["scenarios"]),
            seeds=int(d.get("seeds", 30)),
            configs=configs,
            overrides=dict(d.get("overrides") or {}),
            description=str(d.get("description", "")),
        )


def apply_overrides(sc: Scenario, overrides: dict[str, float]) -> Scenario:
    if not overrides:
        return sc
    data = sc.to_dict()
    unknown = set(overrides) - set(data["params"])
    if unknown:
        raise ValueError(f"parámetros desconocidos: {sorted(unknown)}")
    data["params"].update(overrides)
    data["name"] = sc.name + "".join(f"+{k}={v}" for k, v in overrides.items())
    return from_dict(data)


def _nines(u: float) -> float:
    return float(-np.log10(max(u, 1e-12)))


def _front_summary(ref: Reference, F: np.ndarray) -> dict[str, float]:
    if len(F) == 0:
        return {k: float("nan") for k in METRICS[:-1]} | {"front": 0}
    return {
        "hv2d": ref.hv2d(F),
        "hv3d": ref.hv3d(F),
        "front": len(F),
        "best_cost": float(F[:, 0].min()),
        "best_latency_ms": float(F[:, 1].min()),
        "best_nines": _nines(float(F[:, 2].min())),
    }


def run_compare_seed(ev: Evaluator, config: NSGA2Config) -> dict[str, Any]:
    ref = Reference.for_evaluator(ev)
    curve: list[float] = []
    t0 = time.perf_counter()
    last = None
    for gen in NSGA2(ev, config).iterate():
        last = gen
        if gen.index % CURVE_EVERY == 0 or gen.index == config.generations:
            curve.append(ref.hv3d(gen.archive_F))
    assert last is not None
    seconds = time.perf_counter() - t0
    ga_F = last.archive_F
    t0 = time.perf_counter()
    rnd, _ = random_search(
        ev, last.evaluations, RANDOM_SEED_OFFSET + config.seed, sampling=config.sampling
    )
    rnd_seconds = time.perf_counter() - t0
    return {
        "seed": config.seed,
        "evaluations": last.evaluations,
        "ga": _front_summary(ref, ga_F) | {"seconds": seconds},
        "random": _front_summary(ref, rnd.F) | {"seconds": rnd_seconds},
        "coverage_ga_over_random": coverage(ga_F, rnd.F),
        "coverage_random_over_ga": coverage(rnd.F, ga_F),
        "hv3d_curve": curve,
    }


def summarize(runs: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for method in ("ga", "random"):
        out[method] = {}
        for m in METRICS:
            vals = np.array([r[method][m] for r in runs], dtype=float)
            ok = vals[~np.isnan(vals)]  # NaN: the method found no feasible plan in that run
            out[method][m] = {
                "mean": float(ok.mean()) if len(ok) else float("nan"),
                "std": float(ok.std()) if len(ok) else float("nan"),
                "runs_with_value": len(ok),
            }
    for key in ("coverage_ga_over_random", "coverage_random_over_ga"):
        vals = np.array([r[key] for r in runs])
        out[key] = {"mean": float(vals.mean()), "std": float(vals.std())}
    out["wilcoxon"] = {}
    for m in ("hv2d", "hv3d"):
        a = np.array([r["ga"][m] for r in runs])
        b = np.array([r["random"][m] for r in runs])
        if len(runs) >= 6 and np.any(a != b):
            res = wilcoxon(a, b, alternative="greater")
            out["wilcoxon"][m] = {
                "statistic": float(res.statistic),
                "p_value": float(res.pvalue),
                "ga_wins": int((a > b).sum()),
                "n": len(runs),
            }
    curves = np.array([r["hv3d_curve"] for r in runs])
    out["hv3d_curve"] = {
        "every": CURVE_EVERY,
        "mean": curves.mean(axis=0).tolist(),
        "std": curves.std(axis=0).tolist(),
    }
    return out


def run_validation(sc: Scenario, config: NSGA2Config, seeds: int) -> dict[str, Any]:
    ev = GridEvaluator(sc)
    ref = Reference.for_evaluator(ev)
    t0 = time.perf_counter()
    exact = exact_front(ev)
    brute_seconds = time.perf_counter() - t0
    hv_exact = ref.hv3d(exact.F)
    runs = []
    for s in range(1, seeds + 1):
        cfg = replace(config, seed=s)
        last = NSGA2(ev, cfg).run()[-1]
        F = np.unique(last.F[last.front_mask], axis=0)
        runs.append(
            {
                "seed": s,
                "evaluations": last.evaluations,
                "match_rate": match_rate(F, exact.F),
                "hv3d_ratio": ref.hv3d(F) / hv_exact if hv_exact > 0 else float("nan"),
                "exact_covered": coverage(F, exact.F),
            }
        )
    summary = {
        k: {
            "mean": float(np.mean([r[k] for r in runs])),
            "std": float(np.std([r[k] for r in runs])),
        }
        for k in ("match_rate", "hv3d_ratio", "exact_covered")
    }
    return {
        "plans_in_grid": exact.plans_evaluated,
        "feasible_plans": exact.feasible,
        "exact_front_size": len(exact.F),
        "brute_force_seconds": brute_seconds,
        "evaluations_per_run": runs[0]["evaluations"] if runs else 0,
        "runs": runs,
        "summary": summary,
    }


def run_experiment(spec: ExperimentSpec, *, seeds: int | None = None) -> dict[str, Any]:
    n_seeds = seeds or spec.seeds
    groups = []
    for sc_name in spec.scenarios:
        sc = apply_overrides(load_scenario(sc_name), spec.overrides)
        for raw in spec.configs:
            label = str(raw.get("label", "default"))
            base_cfg = NSGA2Config(**{k: v for k, v in raw.items() if k != "label"})
            group: dict[str, Any] = {
                "scenario": sc.name,
                "label": label,
                "config": base_cfg.to_dict(),
            }
            if spec.kind == "validation":
                group["validation"] = run_validation(sc, base_cfg, n_seeds)
            else:
                ev = Evaluator(sc)
                runs = [
                    run_compare_seed(ev, replace(base_cfg, seed=s)) for s in range(1, n_seeds + 1)
                ]
                rule = ev.evaluate(simple_rule_plan(ev))
                ref = Reference.for_evaluator(ev)
                group["rule"] = {
                    "F": rule.F[0].tolist(),
                    "feasible": bool(rule.feasible[0]),
                    "hv2d": ref.hv2d(rule.F),
                    "hv3d": ref.hv3d(rule.F),
                }
                group["runs"] = runs
                group["summary"] = summarize(runs)
            groups.append(group)
    return {
        "name": spec.name,
        "kind": spec.kind,
        "description": spec.description,
        "seeds": n_seeds,
        "overrides": spec.overrides,
        "groups": groups,
    }


def save_results(result: dict[str, Any], out_dir: str | Path = "results/experiments") -> Path:
    path = Path(out_dir) / f"{result['name']}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    return path
