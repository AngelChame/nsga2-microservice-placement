"""Exact Pareto front of a small, discretized instance, to validate the NSGA-II (D10).

On a grid of CPU levels and traffic shares the whole plan space can be enumerated. The
NSGA-II then runs on the very same grid (genes are snapped to it while decoding), so its
front can be compared point by point with the exact one.

The grid supports scenarios with exactly two servers, where a service has three possible
placements (S1, S2 or both) and, when on both, one free traffic share.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass

import numpy as np

from microgen.evaluator import ArrayLike2D, Evaluator, FloatArray, Plan
from microgen.metrics import nondominated_mask
from microgen.scenario import Scenario

DEFAULT_CPU_LEVELS = (0.5, 1.5, 2.5, 3.5)
DEFAULT_SHARES = (0.25, 0.5, 0.75)


class GridEvaluator(Evaluator):
    """Evaluator whose decoding snaps every plan onto the grid used by the brute force."""

    def __init__(
        self,
        scenario: Scenario,
        cpu_levels: tuple[float, ...] = DEFAULT_CPU_LEVELS,
        shares: tuple[float, ...] = DEFAULT_SHARES,
    ) -> None:
        super().__init__(scenario)
        if self.M != 2:
            raise ValueError("la validación por fuerza bruta usa escenarios de 2 servidores")
        self.cpu_levels = np.array(cpu_levels, dtype=float)
        self.shares = np.array(shares, dtype=float)

    def decode(self, X: ArrayLike2D) -> Plan:
        plan = super().decode(X)
        x = np.atleast_2d(np.asarray(X, dtype=float)).reshape(-1, 3, self.S, self.M)
        level = np.minimum((x[:, 1] * len(self.cpu_levels)).astype(int), len(self.cpu_levels) - 1)
        cpu = self.cpu_levels[level]
        # share of the replica on the first server, from its traffic gene
        idx = np.minimum((x[:, 2, :, 0] * len(self.shares)).astype(int), len(self.shares) - 1)
        first = self.shares[idx]
        weight = np.stack([first, 1.0 - first], axis=-1)
        if plan.exist.ndim == 2:
            return Plan(plan.exist, cpu[0], weight[0])
        return Plan(plan.exist, cpu, weight)

    def plan_count(self) -> int:
        n_cpu, n_sh = len(self.cpu_levels), len(self.shares)
        return int((2 * n_cpu + n_cpu * n_cpu * n_sh) ** self.S)


@dataclass(frozen=True)
class ExactFront:
    F: FloatArray  # objectives of the exact front (feasible, non-dominated)
    plans_evaluated: int
    feasible: int


def _service_options(
    ev: GridEvaluator,
) -> list[tuple[tuple[bool, bool], tuple[float, float], float]]:
    """All (exist, cpu, share-on-S1) choices for one service on two servers."""
    opts: list[tuple[tuple[bool, bool], tuple[float, float], float]] = []
    for c in ev.cpu_levels:
        opts.append(((True, False), (float(c), 0.0), 1.0))
        opts.append(((False, True), (0.0, float(c)), 0.0))
    for c1, c2 in itertools.product(ev.cpu_levels, repeat=2):
        for s in ev.shares:
            opts.append(((True, True), (float(c1), float(c2)), float(s)))
    return opts


def exact_front(ev: GridEvaluator, batch: int = 4000) -> ExactFront:
    """Enumerate every plan of the grid and keep the feasible non-dominated ones."""
    opts = _service_options(ev)
    ex = np.array([o[0] for o in opts], dtype=bool)  # (K, 2)
    cp = np.array([o[1] for o in opts], dtype=float)
    sh = np.array([[o[2], 1.0 - o[2]] for o in opts], dtype=float)
    K, S = len(opts), ev.S
    total = K**S
    best = np.empty((0, 3))
    n_feas = 0
    for start in range(0, total, batch):
        codes = np.arange(start, min(start + batch, total))
        digits = np.stack([(codes // K**i) % K for i in range(S)], axis=1)  # (n, S)
        res = ev.evaluate(Plan(ex[digits], cp[digits], sh[digits]))
        F = res.F[res.feasible]
        n_feas += len(F)
        best = np.vstack([best, F])
        best = np.unique(best[nondominated_mask(best)], axis=0)
    return ExactFront(best, total, n_feas)


def match_rate(found: FloatArray, exact: FloatArray, rtol: float = 1e-9) -> float:
    """Fraction of the exact front that appears (same objectives) in ``found``."""
    if len(exact) == 0:
        return 0.0
    if len(found) == 0:
        return 0.0
    close = np.isclose(found[:, None, :], exact[None, :, :], rtol=rtol, atol=1e-12).all(axis=2)
    return float(close.any(axis=0).mean())
