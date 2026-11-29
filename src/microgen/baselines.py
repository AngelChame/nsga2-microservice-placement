"""Baselines the NSGA-II is compared against (D9): random search and a simple rule."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from microgen.evaluator import Evaluator, FloatArray, Plan
from microgen.metrics import nondominated_mask
from microgen.sampling import sample


@dataclass(frozen=True)
class Archive:
    """Feasible non-dominated plans found by a search, with how they were found."""

    X: FloatArray  # genes of the archived plans
    F: FloatArray  # their objectives
    evaluations: int
    n_feasible: int


def random_search(
    ev: Evaluator,
    evaluations: int,
    seed: int,
    *,
    batch: int = 2000,
    checkpoints: int = 0,
    sampling: str = "varied",
) -> tuple[Archive, list[Archive]]:
    """Random genomes, drawn with the same sampler as the GA's first population (D38),
    with the same budget as the GA.

    Returns the final archive and, if ``checkpoints`` > 0, the archive every
    ``checkpoints`` evaluations (to draw how the random front grows).
    """
    if evaluations < 1:
        raise ValueError("evaluations debe ser >= 1")
    rng = np.random.default_rng(seed)
    X_arch = np.empty((0, ev.n_genes))
    F_arch = np.empty((0, 3))
    n_feas = 0
    done = 0
    snaps: list[Archive] = []
    next_snap = checkpoints if checkpoints > 0 else None
    while done < evaluations:
        n = min(batch, evaluations - done)
        if next_snap is not None:
            n = min(n, next_snap - done)
        X = sample(sampling, rng, n, ev.S, ev.M)
        res = ev.evaluate_genes(X)
        feas = res.feasible
        n_feas += int(feas.sum())
        X_arch = np.vstack([X_arch, X[feas]])
        F_arch = np.vstack([F_arch, res.F[feas]])
        keep = nondominated_mask(F_arch)
        X_arch, F_arch = X_arch[keep], F_arch[keep]
        done += n
        if next_snap is not None and done == next_snap:
            snaps.append(Archive(X_arch.copy(), F_arch.copy(), done, n_feas))
            next_snap += checkpoints
    return Archive(X_arch, F_arch, done, n_feas), snaps


def simple_rule_plan(ev: Evaluator, n_servers: int = 2, utilization: float = 0.6) -> Plan:
    """Every service replicated on the ``n_servers`` most available servers (ties: cheaper
    first), equal traffic weights, and CPU sized for the target utilization per replica,
    clipped to the CPU range of the scenario (D9)."""
    if not 1 <= n_servers <= ev.M:
        raise ValueError(f"n_servers debe estar entre 1 y {ev.M}")
    if not 0 < utilization < ev.ucap:
        raise ValueError(f"utilization debe estar en (0, {ev.ucap})")
    order = np.lexsort((ev.price, -ev.avail))[:n_servers]
    exist = np.zeros((ev.S, ev.M), dtype=bool)
    exist[:, order] = True
    load = ev.lam * ev.v / n_servers  # req/s per replica
    cpu_needed = np.clip(load / (utilization * ev.k), ev.cpu_min, ev.cpu_max)
    cpu = np.where(exist, cpu_needed[:, None], 0.0)
    weight = np.where(exist, 0.5, 0.0)
    return Plan(exist, cpu, weight)
