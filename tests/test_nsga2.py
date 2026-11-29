import numpy as np
import pytest

from microgen.evaluator import Evaluator
from microgen.nsga2 import (
    NSGA2,
    NSGA2Config,
    constrained_dominance,
    crowding_distance,
    gaussian_mutation,
    non_dominated_sort,
    polynomial_mutation,
    sbx_crossover,
)


# ----------------------------------------------------------- naive references
def naive_dominates(fa, va, fb, vb):
    if va <= 0 < vb:
        return True
    if vb <= 0 < va:
        return False
    if va > 0 and vb > 0:
        return va < vb
    return all(x <= y for x, y in zip(fa, fb, strict=True)) and any(
        x < y for x, y in zip(fa, fb, strict=True)
    )


def naive_sort(F, v):
    n = len(F)
    rank = [-1] * n
    remaining = set(range(n))
    r = 0
    while remaining:
        front = [
            p
            for p in remaining
            if not any(naive_dominates(F[q], v[q], F[p], v[p]) for q in remaining if q != p)
        ]
        for p in front:
            rank[p] = r
            remaining.discard(p)
        r += 1
    return rank


def random_objectives(seed, n=60):
    rng = np.random.default_rng(seed)
    F = rng.integers(0, 6, size=(n, 3)).astype(float)  # many ties on purpose
    v = np.where(rng.random(n) < 0.3, rng.integers(1, 4, n).astype(float), 0.0)
    return F, v


@pytest.mark.parametrize("seed", range(5))
def test_non_dominated_sort_matches_naive(seed):
    F, v = random_objectives(seed)
    assert non_dominated_sort(F, v).tolist() == naive_sort(F, v)


def test_constrained_dominance_rules():
    F = np.array([[5.0, 5, 5], [1.0, 1, 1], [9.0, 9, 9], [1.0, 1, 1]])
    v = np.array([0.0, 2.0, 0.0, 1.0])
    D = constrained_dominance(F, v)
    assert D[0, 1] and D[0, 3]  # feasible beats infeasible, whatever the objectives
    assert D[3, 1] and not D[1, 3]  # smaller violation wins between infeasible plans
    assert D[0, 2] and not D[2, 0]  # Pareto dominance between feasible plans
    assert not D.diagonal().any()


def test_crowding_distance():
    F = np.array([[0.0, 4, 0], [1.0, 3, 0], [2.0, 2, 0], [4.0, 0, 0], [9.0, 9, 9]])
    rank = np.array([0, 0, 0, 0, 1])
    cd = crowding_distance(F, rank)
    assert np.isinf(cd[[0, 3, 4]]).all()  # boundaries and a one-member front
    assert cd[1] == pytest.approx(2 / 4 + 2 / 4)
    assert cd[2] == pytest.approx(3 / 4 + 3 / 4)


def test_variation_operators_keep_genes_in_bounds():
    rng = np.random.default_rng(0)
    a, b = rng.random((50, 72)), rng.random((50, 72))
    c1, c2 = sbx_crossover(a, b, rng, eta=15, prob=1.0)
    m = gaussian_mutation(c1, rng, prob=0.5, sigma=0.5)
    for arr in (c1, c2, m):
        assert ((arr >= 0) & (arr <= 1)).all()
    p = polynomial_mutation(c2, rng, prob=0.5, eta=20)
    assert ((p >= 0) & (p <= 1)).all()
    # genes not recombined are copied from a parent (possibly swapped)
    same = np.isclose(c1, a) | np.isclose(c1, b)
    assert 0.3 < same.mean() < 0.8


def test_polynomial_mutation_is_local_and_unbiased():
    rng = np.random.default_rng(1)
    X = np.full((4000, 10), 0.5)
    Y = polynomial_mutation(X, rng, prob=1.0, eta=20)
    assert abs((Y - X).mean()) < 0.005  # symmetric around the parent
    assert np.median(np.abs(Y - X)) < 0.05  # most changes are small (eta = 20)
    edge = polynomial_mutation(np.zeros((2000, 5)), rng, prob=1.0, eta=20)
    assert (edge >= 0).all() and edge.max() > 0  # moves away from the bound


def test_operators_with_zero_probability_are_identity():
    rng = np.random.default_rng(0)
    a, b = rng.random((10, 8)), rng.random((10, 8))
    c1, c2 = sbx_crossover(a, b, rng, eta=15, prob=0.0)
    np.testing.assert_array_equal(c1, a)
    np.testing.assert_array_equal(c2, b)
    np.testing.assert_array_equal(gaussian_mutation(a, rng, 0.0, 0.3), a)
    np.testing.assert_array_equal(polynomial_mutation(a, rng, 0.0, 20), a)


def test_invalid_config_is_rejected():
    with pytest.raises(ValueError):
        NSGA2Config(pop_size=2)
    with pytest.raises(ValueError):
        NSGA2Config(mutation_prob=1.5)
    with pytest.raises(ValueError):
        NSGA2Config(mutation="bitflip")
    assert NSGA2Config().gene_mutation_prob(72) == pytest.approx(1 / 72)


# ----------------------------------------------------------------- algorithm
SMALL = NSGA2Config(pop_size=40, generations=60, seed=3)


def test_run_shape_and_evaluation_count(base):
    gens = NSGA2(Evaluator(base), SMALL).run()
    assert len(gens) == SMALL.generations + 1
    assert [g.index for g in gens] == list(range(SMALL.generations + 1))
    last = gens[-1]
    assert last.X.shape == (40, 72) and last.F.shape == (40, 3)
    assert last.evaluations == 40 * 61
    assert ((last.X >= 0) & (last.X <= 1)).all()


def test_same_seed_reproduces_the_run(base):
    a = NSGA2(Evaluator(base), SMALL).run()[-1]
    b = NSGA2(Evaluator(base), SMALL).run()[-1]
    np.testing.assert_array_equal(a.X, b.X)
    np.testing.assert_array_equal(a.F, b.F)
    c = NSGA2(Evaluator(base), NSGA2Config(pop_size=40, generations=60, seed=4)).run()[-1]
    assert not np.array_equal(a.F, c.F)


def test_population_becomes_feasible_and_fronts_are_consistent(base):
    last = NSGA2(Evaluator(base), SMALL).run()[-1]
    assert last.feasible.all()
    np.testing.assert_array_equal(last.rank, non_dominated_sort(last.F, last.violation))
    front = last.F[last.front_mask]
    D = constrained_dominance(front, np.zeros(len(front)))
    assert not D.any()  # no member of the first front dominates another


def coverage(A, B):
    """Fraction of B dominated by at least one member of A (feasible fronts)."""
    le = (A[:, None, :] <= B[None, :, :]).all(axis=2)
    lt = (A[:, None, :] < B[None, :, :]).any(axis=2)
    return float((le & lt).any(axis=0).mean())


def nondominated(F):
    D = constrained_dominance(F, np.zeros(len(F)))
    return F[~D.any(axis=0)]


def test_beats_random_search_with_the_same_evaluations(base):
    """Same setting as the JS prototype (population 80, 100 generations), 3 seeds."""
    ev = Evaluator(base)
    ga_dom, rnd_dom, ga_ext, rnd_ext = [], [], [], []
    for seed in (1, 2, 3):
        last = NSGA2(ev, NSGA2Config(pop_size=80, generations=100, seed=seed)).run()[-1]
        ga_front = last.F[last.front_mask]
        rng = np.random.default_rng(100 + seed)
        rnd = ev.evaluate_genes(rng.random((last.evaluations, ev.n_genes)))
        rnd_front = nondominated(rnd.F[rnd.feasible])
        ga_dom.append(coverage(ga_front, rnd_front))
        rnd_dom.append(coverage(rnd_front, ga_front))
        ga_ext.append(ga_front.min(axis=0))
        rnd_ext.append(rnd_front.min(axis=0))
    assert np.mean(ga_dom) > 0.5
    assert np.mean(rnd_dom) < 0.15
    # on average the GA finds cheaper and faster plans than random sampling
    assert (np.mean(ga_ext, axis=0)[:2] < np.mean(rnd_ext, axis=0)[:2]).all()


def test_odd_population_size(base):
    last = NSGA2(Evaluator(base), NSGA2Config(pop_size=11, generations=3)).run()[-1]
    assert len(last.X) == 11 and last.evaluations == 44
