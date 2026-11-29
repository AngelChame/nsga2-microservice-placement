"""One-run comparison of the NSGA-II against random search and the simple rule (same budget)."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

import numpy as np

from microgen.baselines import Archive, random_search, simple_rule_plan
from microgen.evaluator import Evaluator, FloatArray
from microgen.metrics import Reference, coverage, extremes, knee_point
from microgen.nsga2 import NSGA2, Generation, NSGA2Config
from microgen.scenario import Scenario


@dataclass(frozen=True)
class Comparison:
    scenario: str
    config: NSGA2Config
    evaluations: int
    ga: Generation
    ga_front: FloatArray
    random: Archive
    rule: FloatArray  # (1, 3)
    rule_feasible: bool
    ga_seconds: float
    random_seconds: float
    reference: Reference

    def rows(self) -> list[dict[str, Any]]:
        """Table rows: one per method, with the measures of the comparison."""
        ref = self.reference
        out = []
        for name, F in (("NSGA-II", self.ga_front), ("Aleatoria", self.random.F)):
            out.append(
                {
                    "method": name,
                    "front_size": len(F),
                    "hv2d": ref.hv2d(F),
                    "hv3d": ref.hv3d(F),
                    "best_cost": float(np.min(F[:, 0])) if len(F) else float("nan"),
                    "best_latency_ms": float(np.min(F[:, 1])) if len(F) else float("nan"),
                    "best_unavailability": float(np.min(F[:, 2])) if len(F) else float("nan"),
                }
            )
        out.append(
            {
                "method": "Regla simple",
                "front_size": 1,
                "hv2d": ref.hv2d(self.rule),
                "hv3d": ref.hv3d(self.rule),
                "best_cost": float(self.rule[0, 0]),
                "best_latency_ms": float(self.rule[0, 1]),
                "best_unavailability": float(self.rule[0, 2]),
            }
        )
        out[0]["covers_other"] = coverage(self.ga_front, self.random.F)
        out[1]["covers_other"] = coverage(self.random.F, self.ga_front)
        out[2]["covers_other"] = coverage(self.rule, self.ga_front)
        return out

    def picks(self) -> dict[str, int]:
        """Indices in ``ga_front`` of the three extremes and the balanced (knee) plan."""
        p = extremes(self.ga_front)
        p["balanced"] = knee_point(self.ga_front)
        return p


def compare_once(scenario: Scenario, config: NSGA2Config, random_seed: int) -> Comparison:
    ev = Evaluator(scenario)
    t0 = time.perf_counter()
    last = NSGA2(ev, config).run()[-1]
    ga_seconds = time.perf_counter() - t0
    t0 = time.perf_counter()
    rnd, _ = random_search(ev, last.evaluations, random_seed)
    random_seconds = time.perf_counter() - t0
    rule_ev = ev.evaluate(simple_rule_plan(ev))
    front = np.unique(last.F[last.front_mask], axis=0)
    return Comparison(
        scenario=scenario.name,
        config=config,
        evaluations=last.evaluations,
        ga=last,
        ga_front=front,
        random=rnd,
        rule=rule_ev.F,
        rule_feasible=bool(rule_ev.feasible[0]),
        ga_seconds=ga_seconds,
        random_seconds=random_seconds,
        reference=Reference.for_evaluator(ev),
    )
