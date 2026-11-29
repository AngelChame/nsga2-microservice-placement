"""NSGA-II written for MicroGen (Deb et al., 2002), with constrained dominance.

Crowding distances are measured on (cost, latency, log10 unavailability): dominance is the
same on any monotonic transform, but spacing plans by "nines" keeps the highly available end
of the front populated (D34).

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
from microgen.metrics import nondominated_mask, transform
from microgen.sampling import SAMPLERS, sample

IntArray = NDArray[np.int64]


MUTATIONS = ("polynomial", "gaussian")


@dataclass(frozen=True)
class NSGA2Config:
    pop_size: int = 100
    generations: int = 300
    crossover_prob: float = 0.9  # per pair of parents
    crossover_eta: float = 15.0  # SBX distribution index
    mutation: str = "polynomial"  # "polynomial" (Deb) or "gaussian"
    mutation_prob: float | None = None  # per gene; None = 1 / number of genes
    mutation_eta: float = 20.0  # distribution index of the polynomial mutation
    mutation_sigma: float = 0.1  # std. dev. of the Gaussian mutation, in gene units
    sampling: str = "varied"  # initial population: "varied" or "uniform" (D38)
    seed: int = 1

    def __post_init__(self) -> None:
        if self.pop_size < 4:
            raise ValueError("pop_size debe ser al menos 4")
        if self.generations < 0:
            raise ValueError("generations debe ser >= 0")
        if not 0.0 <= self.crossover_prob <= 1.0:
            raise ValueError("crossover_prob debe estar en [0, 1]")
        if self.mutation_prob is not None and not 0.0 <= self.mutation_prob <= 1.0:
            raise ValueError("mutation_prob debe estar en [0, 1]")
        if self.sampling not in SAMPLERS:
            raise ValueError(f"sampling debe ser uno de {SAMPLERS}")
        if self.mutation not in MUTATIONS:
            raise ValueError(f"mutation debe ser una de {MUTATIONS}")
        if min(self.crossover_eta, self.mutation_eta, self.mutation_sigma) < 0:
            raise ValueError("crossover_eta, mutation_eta y mutation_sigma deben ser >= 0")

    def gene_mutation_prob(self, n_genes: int) -> float:
        return self.mutation_prob if self.mutation_prob is not None else 1.0 / n_genes

    def to_dict(self) -> dict[str, float | int | str | None]:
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
    archive_X: FloatArray  # every feasible non-dominated plan found so far (D39)
    archive_F: FloatArray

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
def _sbx_betaq(beta: FloatArray, u: FloatArray, eta: float) -> FloatArray:
    alpha = 2.0 - beta ** (-(eta + 1.0))
    return np.where(
        u <= 1.0 / alpha,
        (u * alpha) ** (1.0 / (eta + 1.0)),
        (1.0 / (2.0 - u * alpha)) ** (1.0 / (eta + 1.0)),
    )


def sbx_crossover(
    a: FloatArray, b: FloatArray, rng: np.random.Generator, eta: float, prob: float
) -> tuple[FloatArray, FloatArray]:
    """Simulated binary crossover with bounds [0, 1] (Deb and Agrawal; bounded form of the
    NSGA-II reference code). Rows are pairs of parents.

    A pair is crossed with probability ``prob``; inside a crossed pair each gene is
    recombined with probability 0.5, and the two children swap that gene with probability
    0.5. The spread factor accounts for the bounds, so children never need clipping.
    """
    n_pairs, n = a.shape
    pair_mask: BoolArray = np.asarray(rng.random(n_pairs) < prob)
    gene_mask = (rng.random((n_pairs, n)) < 0.5) & (np.abs(a - b) > 1e-14)
    mask = gene_mask & pair_mask[:, None]
    u = rng.random((n_pairs, n))
    swap = rng.random((n_pairs, n)) < 0.5

    y1, y2 = np.minimum(a, b), np.maximum(a, b)
    delta = np.where(mask, y2 - y1, 1.0)  # avoid division by zero where not recombined
    beta_low = 1.0 + 2.0 * y1 / delta
    beta_high = 1.0 + 2.0 * (1.0 - y2) / delta
    c1 = 0.5 * ((y1 + y2) - _sbx_betaq(beta_low, u, eta) * (y2 - y1))
    c2 = 0.5 * ((y1 + y2) + _sbx_betaq(beta_high, u, eta) * (y2 - y1))
    c1, c2 = np.clip(c1, 0.0, 1.0), np.clip(c2, 0.0, 1.0)  # guards rounding only
    first = np.where(swap, c2, c1)
    second = np.where(swap, c1, c2)
    return np.where(mask, first, a), np.where(mask, second, b)


def polynomial_mutation(
    X: FloatArray, rng: np.random.Generator, prob: float, eta: float
) -> FloatArray:
    """Polynomial mutation with bounds [0, 1] (Deb and Goyal), as in the NSGA-II code."""
    mask = rng.random(X.shape) < prob
    u = rng.random(X.shape)
    power = 1.0 / (eta + 1.0)
    low = 2.0 * u + (1.0 - 2.0 * u) * (1.0 - X) ** (eta + 1.0)  # uses distance to 0
    high = 2.0 * (1.0 - u) + 2.0 * (u - 0.5) * X ** (eta + 1.0)  # uses distance to 1
    deltaq = np.where(u < 0.5, low**power - 1.0, 1.0 - high**power)
    return np.clip(np.where(mask, X + deltaq, X), 0.0, 1.0)


def gaussian_mutation(
    X: FloatArray, rng: np.random.Generator, prob: float, sigma: float
) -> FloatArray:
    """Gaussian mutation clipped to [0, 1] (the operator of the JS prototype)."""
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
        pm = cfg.gene_mutation_prob(children.shape[1])
        if cfg.mutation == "gaussian":
            return gaussian_mutation(children, rng, pm, cfg.mutation_sigma)
        return polynomial_mutation(children, rng, pm, cfg.mutation_eta)

    @staticmethod
    def _survivors(rank: IntArray, cd: FloatArray, n: int) -> IntArray:
        """Best n indices: by rank, and by crowding distance (descending) inside a rank."""
        order = np.lexsort((-cd, rank))  # primary key: rank; secondary: -crowding
        return np.asarray(np.sort(order[:n], kind="stable"), dtype=np.int64)

    @staticmethod
    def _update_archive(
        aX: FloatArray, aF: FloatArray, X: FloatArray, F: FloatArray, viol: FloatArray
    ) -> tuple[FloatArray, FloatArray]:
        """Add the feasible plans of a batch and keep the non-dominated, distinct ones."""
        feas = viol <= 0.0
        if not feas.any():
            return aX, aF
        X2, F2 = np.vstack([aX, X[feas]]), np.vstack([aF, F[feas]])
        keep = nondominated_mask(F2)
        X2, F2 = X2[keep], F2[keep]
        _, first = np.unique(F2, axis=0, return_index=True)
        first.sort()
        return X2[first], F2[first]

    def iterate(self) -> Iterator[Generation]:
        cfg = self.config
        rng = np.random.default_rng(cfg.seed)
        X = sample(cfg.sampling, rng, cfg.pop_size, self.evaluator.S, self.evaluator.M)
        F, viol = self._evaluate(X)
        rank = non_dominated_sort(F, viol)
        cd = crowding_distance(transform(F), rank)
        aX, aF = self._update_archive(np.empty((0, X.shape[1])), np.empty((0, 3)), X, F, viol)
        gen = Generation(0, cfg.pop_size, X, F, viol, rank, cd, aX, aF)
        yield gen

        for g in range(1, cfg.generations + 1):
            Q = self._offspring(rng, gen)
            FQ, vQ = self._evaluate(Q)
            aX, aF = self._update_archive(aX, aF, Q, FQ, vQ)
            RX = np.vstack([gen.X, Q])
            RF = np.vstack([gen.F, FQ])
            rv = np.concatenate([gen.violation, vQ])
            r_rank = non_dominated_sort(RF, rv)
            r_cd = crowding_distance(transform(RF), r_rank)
            keep = self._survivors(r_rank, r_cd, cfg.pop_size)
            X, F, viol = RX[keep], RF[keep], rv[keep]
            # Ranks and crowding are recomputed on the survivors so that they describe
            # the population as it is now (they drive the next tournament and the UI).
            rank = non_dominated_sort(F, viol)
            cd = crowding_distance(transform(F), rank)
            gen = Generation(g, gen.evaluations + len(Q), X, F, viol, rank, cd, aX, aF)
            yield gen

    def run(self) -> list[Generation]:
        return list(self.iterate())
