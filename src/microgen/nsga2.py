"""NSGA-II written for MicroGen (Deb et al., 2002), with constrained dominance.

The algorithm is exposed as a generator (:meth:`NSGA2.iterate`) that yields one
:class:`Generation` at a time, so a caller (CLI, experiment, WebSocket server) can
record, stream, pause or step through it. Runs are fully determined by the scenario,
the configuration and the seed: the same inputs reproduce the same run bit for bit.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import asdict, dataclass

import numpy as np
from numpy.typing import NDArray

from microgen.evaluator import BoolArray, Evaluator, FloatArray

IntArray = NDArray[np.int64]


@dataclass(frozen=True)
class NSGA2Config:
    pop_size: int = 100
    generations: int = 300
    crossover_prob: float = 0.9  # per pair of parents
    crossover_eta: float = 15.0  # SBX distribution index
    mutation_prob: float = 0.05  # per gene
    mutation_sigma: float = 0.1  # std. dev. of the Gaussian mutation, in gene units
    seed: int = 1

    def __post_init__(self) -> None:
        if self.pop_size < 4:
            raise ValueError("pop_size debe ser al menos 4")
        if self.generations < 0:
            raise ValueError("generations debe ser >= 0")
        for name in ("crossover_prob", "mutation_prob"):
            if not 0.0 <= getattr(self, name) <= 1.0:
                raise ValueError(f"{name} debe estar en [0, 1]")
        if self.crossover_eta < 0 or self.mutation_sigma < 0:
            raise ValueError("crossover_eta y mutation_sigma deben ser >= 0")

    def to_dict(self) -> dict[str, float | int]:
        return asdict(self)


@dataclass(frozen=True)
class Generation:
    """State of the population after a generation (generation 0 = initial population)."""

    index: int
    evaluations: int  # cumulative number of evaluated plans
    X: FloatArray  # (N, n_genes)
    F: FloatArray  # (N, 3) cost, latency_ms, unavailability
    violation: FloatArray  # (N,)
    rank: IntArray  # (N,) non-domination rank, 0 = first front
    crowding: FloatArray  # (N,)

    @property
    def feasible(self) -> BoolArray:
        return np.asarray(self.violation <= 0.0)

    @property
    def front_mask(self) -> BoolArray:
        """Feasible members of the first front: the current Pareto approximation."""
        return np.asarray((self.rank == 0) & self.feasible)


# --------------------------------------------------------------------- dominance
def constrained_dominance(F: FloatArray, violation: FloatArray) -> BoolArray:
    """Matrix D with D[p, q] = True when plan p constrained-dominates plan q (Deb's rule).

    * a feasible plan dominates every infeasible one;
    * between infeasible plans, the smaller total violation dominates;
    * between feasible plans, ordinary Pareto dominance (minimization).
    """
    feas = violation <= 0.0
    le = (F[:, None, :] <= F[None, :, :]).all(axis=2)
    lt = (F[:, None, :] < F[None, :, :]).any(axis=2)
    pareto = le & lt
    fp, fq = feas[:, None], feas[None, :]
    less_violation = violation[:, None] < violation[None, :]
    return np.asarray((fp & fq & pareto) | (fp & ~fq) | (~fp & ~fq & less_violation))


def non_dominated_sort(F: FloatArray, violation: FloatArray) -> IntArray:
    """Rank of each plan: 0 for the first front, 1 for the next one, and so on."""
    dom = constrained_dominance(F, violation)
    n = len(F)
    dominated_by = dom.sum(axis=0)  # how many plans dominate each plan
    rank = np.full(n, -1, dtype=np.int64)
    current = np.flatnonzero(dominated_by == 0)
    r = 0
    while current.size:
        rank[current] = r
        dominated_by = dominated_by - dom[current].sum(axis=0)
        dominated_by[rank >= 0] = -1  # already ranked: never selected again
        current = np.flatnonzero(dominated_by == 0)
        r += 1
    return rank


def crowding_distance(F: FloatArray, rank: IntArray) -> FloatArray:
    """Crowding distance computed inside each front; boundary plans get infinity."""
    cd = np.zeros(len(F))
    for r in np.unique(rank):
        idx = np.flatnonzero(rank == r)
        if idx.size < 3:
            cd[idx] = np.inf
            continue
        for m in range(F.shape[1]):
            order = idx[np.argsort(F[idx, m], kind="stable")]
            lo, hi = F[order[0], m], F[order[-1], m]
            cd[order[0]] = cd[order[-1]] = np.inf
            if hi - lo <= 0:
                continue
            cd[order[1:-1]] += (F[order[2:], m] - F[order[:-2], m]) / (hi - lo)
    return cd


# --------------------------------------------------------------------- variation
def sbx_crossover(
    a: FloatArray, b: FloatArray, rng: np.random.Generator, eta: float, prob: float
) -> tuple[FloatArray, FloatArray]:
    """Simulated binary crossover for genes in [0, 1] (rows are pairs of parents).

    Each gene of a pair that is crossed is recombined with probability 0.5; children
    are clipped to [0, 1].
    """
    n_pairs, n = a.shape
    u = rng.random((n_pairs, n))
    beta = np.where(
        u <= 0.5,
        (2.0 * u) ** (1.0 / (eta + 1.0)),
        (1.0 / (2.0 * (1.0 - u))) ** (1.0 / (eta + 1.0)),
    )
    gene_mask = (rng.random((n_pairs, n)) < 0.5) & (np.abs(a - b) > 1e-14)
    pair_mask: BoolArray = np.asarray(rng.random(n_pairs) < prob)
    mask = gene_mask & pair_mask[:, None]
    c1 = np.where(mask, 0.5 * ((1 + beta) * a + (1 - beta) * b), a)
    c2 = np.where(mask, 0.5 * ((1 - beta) * a + (1 + beta) * b), b)
    return np.clip(c1, 0.0, 1.0), np.clip(c2, 0.0, 1.0)


def gaussian_mutation(
    X: FloatArray, rng: np.random.Generator, prob: float, sigma: float
) -> FloatArray:
    mask = rng.random(X.shape) < prob
    noise = rng.standard_normal(X.shape) * sigma
    return np.clip(np.where(mask, X + noise, X), 0.0, 1.0)


# ------------------------------------------------------------------- algorithm
class NSGA2:
    def __init__(self, evaluator: Evaluator, config: NSGA2Config | None = None) -> None:
        self.evaluator = evaluator
        self.config = config or NSGA2Config()

    def _evaluate(self, X: FloatArray) -> tuple[FloatArray, FloatArray]:
        ev = self.evaluator.evaluate_genes(X)
        return ev.F, ev.violation

    def _tournament(
        self, rng: np.random.Generator, rank: IntArray, cd: FloatArray, n: int
    ) -> IntArray:
        """Binary tournament: lower rank wins, then larger crowding distance."""
        pair = rng.integers(0, len(rank), size=(2, n))
        a, b = pair[0], pair[1]
        a_wins = (rank[a] < rank[b]) | ((rank[a] == rank[b]) & (cd[a] >= cd[b]))
        return np.asarray(np.where(a_wins, a, b), dtype=np.int64)

    def _offspring(self, rng: np.random.Generator, gen: Generation) -> FloatArray:
        cfg = self.config
        n_pairs = (cfg.pop_size + 1) // 2
        parents = self._tournament(rng, gen.rank, gen.crowding, 2 * n_pairs)
        a, b = gen.X[parents[:n_pairs]], gen.X[parents[n_pairs:]]
        c1, c2 = sbx_crossover(a, b, rng, cfg.crossover_eta, cfg.crossover_prob)
        children = np.empty((2 * n_pairs, a.shape[1]))
        children[0::2], children[1::2] = c1, c2
        children = children[: cfg.pop_size]
        return gaussian_mutation(children, rng, cfg.mutation_prob, cfg.mutation_sigma)

    @staticmethod
    def _survivors(rank: IntArray, cd: FloatArray, n: int) -> IntArray:
        """Best n indices: by rank, and by crowding distance (descending) inside a rank."""
        order = np.lexsort((-cd, rank))  # primary key: rank; secondary: -crowding
        return np.asarray(np.sort(order[:n], kind="stable"), dtype=np.int64)

    def iterate(self) -> Iterator[Generation]:
        cfg = self.config
        rng = np.random.default_rng(cfg.seed)
        X = rng.random((cfg.pop_size, self.evaluator.n_genes))
        F, viol = self._evaluate(X)
        rank = non_dominated_sort(F, viol)
        cd = crowding_distance(F, rank)
        gen = Generation(0, cfg.pop_size, X, F, viol, rank, cd)
        yield gen

        for g in range(1, cfg.generations + 1):
            Q = self._offspring(rng, gen)
            FQ, vQ = self._evaluate(Q)
            RX = np.vstack([gen.X, Q])
            RF = np.vstack([gen.F, FQ])
            rv = np.concatenate([gen.violation, vQ])
            r_rank = non_dominated_sort(RF, rv)
            r_cd = crowding_distance(RF, r_rank)
            keep = self._survivors(r_rank, r_cd, cfg.pop_size)
            X, F, viol = RX[keep], RF[keep], rv[keep]
            # Ranks and crowding are recomputed on the survivors so that they describe
            # the population as it is now (they drive the next tournament and the UI).
            rank = non_dominated_sort(F, viol)
            cd = crowding_distance(F, rank)
            gen = Generation(g, gen.evaluations + len(Q), X, F, viol, rank, cd)
            yield gen

    def run(self) -> list[Generation]:
        return list(self.iterate())
