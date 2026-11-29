import numpy as np
import pytest

from conftest import make_scenario
from microgen.evaluator import Evaluator, Plan
from reference_evaluator import ReferenceModel

ONE = np.ones((3, 2))
HALF = np.full((3, 2), 0.5)


def plan(exist, cpu=ONE, weight=HALF):
    return Plan(np.array(exist, bool), np.asarray(cpu, float), np.asarray(weight, float))


# ------------------------------------------------- MODEL.md verification cases
@pytest.mark.parametrize(
    ("exist", "cost", "latency", "unav"),
    [
        ([[1, 0], [1, 0], [1, 0]], 4.50, 60.3, 0.05),  # A: everything on S1
        ([[0, 1], [0, 1], [0, 1]], 5.40, 60.3, 0.01),  # B: everything on S2
        ([[1, 0], [0, 1], [1, 0]], 4.80, 63.5, 1 - 0.95 * 0.99),  # C: dominated by A
        ([[1, 1], [1, 1], [1, 1]], 9.90, 32.1, 0.05 * 0.01),  # D: replicated on both
    ],
    ids=["A", "B", "C", "D"],
)
def test_verification_cases(toy, exist, cost, latency, unav):
    ev = Evaluator(toy).evaluate(plan(exist))
    c, lat, u = ev.F[0]
    assert c == pytest.approx(cost, abs=0.005)
    assert lat == pytest.approx(latency, abs=0.05)
    assert u == pytest.approx(unav, abs=1e-12)
    assert ev.violation[0] == 0 and ev.feasible[0]


def test_case_e_overloaded_frontend_is_infeasible(toy):
    cpu = ONE.copy()
    cpu[0, 0] = 0.5
    ev = Evaluator(toy).evaluate(plan([[1, 0], [1, 0], [1, 0]], cpu))
    assert ev.F[0, 0] == pytest.approx(4.00, abs=0.005)
    assert ev.F[0, 1] == pytest.approx(10035, abs=5)
    assert ev.violation[0] > 0 and not ev.feasible[0]


def simple_rule_plan(ev: Evaluator) -> Plan:
    exist = np.zeros((6, 4), bool)
    cpu = np.zeros((6, 4))
    for i in range(6):
        for j in (2, 3):
            exist[i, j] = True
            cpu[i, j] = min(4, max(0.5, ev.lam * ev.v[i] / 2 / (0.6 * ev.k[i])))
    return Plan(exist, cpu, np.full((6, 4), 0.5))


def test_simple_rule_plan_matches_verified_numbers(base):
    ev = Evaluator(base)
    res = ev.evaluate(simple_rule_plan(ev))
    c, lat, u = res.F[0]
    assert c == pytest.approx(16.07, abs=0.01)
    assert lat == pytest.approx(148.4, abs=0.1)
    assert u == pytest.approx(1.0e-5, abs=1e-7)
    assert res.violation[0] == 0


# --------------------------------------------- agreement with the reference code
def reference_for(sc):
    return ReferenceModel(
        k=[s.k for s in sc.services],
        v=[s.v for s in sc.services],
        price=[s.price for s in sc.servers],
        avail=[s.availability for s in sc.servers],
        cap=[s.capacity for s in sc.servers],
        fixed=sc.fixed_cost,
        lam=sc.traffic,
        net=sc.network_latency_ms,
        ucap=sc.max_utilization,
    )


def test_batch_matches_scalar_reference_on_random_genomes(base):
    ev, ref = Evaluator(base), reference_for(base)
    rng = np.random.default_rng(123)
    X = rng.random((400, ev.n_genes))
    X[:100, : ev.S * ev.M] *= 0.6  # many services without replicas -> exercises repair
    out = ev.evaluate_genes(X)
    for x, f, viol in zip(X, out.F, out.violation, strict=True):
        c, lat, u, v = ref.evaluate_vector(x)
        np.testing.assert_allclose(f, [c, lat, u], rtol=1e-10, atol=1e-12)
        assert viol == pytest.approx(v, rel=1e-10, abs=1e-12)


def test_single_and_batch_agree(base):
    ev = Evaluator(base)
    X = np.random.default_rng(5).random((7, ev.n_genes))
    batch = ev.evaluate_genes(X)
    for n in range(7):
        one = ev.evaluate(ev.decode(X[n]))
        np.testing.assert_array_equal(one.F[0], batch.F[n])


# ---------------------------------------------------------------- constraints
def test_capacity_excess_is_a_violation(base):
    ev = Evaluator(base)
    exist = np.zeros((6, 4), bool)
    exist[:, 0] = True  # all six services on S1 with 4 CPU each: 24 > 8
    res = ev.evaluate(Plan(exist, np.full((6, 4), 4.0), np.full((6, 4), 0.5)))
    assert res.violation[0] == pytest.approx(24 - 8)


def test_service_without_replica_is_a_violation(toy):
    res = Evaluator(toy).evaluate(plan([[1, 0], [0, 0], [1, 0]]))
    assert res.violation[0] >= 1
    assert np.isfinite(res.F).all()


def test_decode_repairs_services_without_replicas(base):
    ev = Evaluator(base)
    x = np.full(ev.n_genes, 0.3)
    x[2 * ev.M + 1] = 0.45  # service 2 prefers server 1
    p = ev.decode(x)
    assert p.exist.sum(axis=1).tolist() == [1] * ev.S
    assert p.exist[2, 1]


def test_cheapest_and_most_expensive_plans(base):
    ev = Evaluator(base)
    # Most expensive possible plan: 24 replicas, every server full (8 CPU) -> 54.4.
    full = ev.evaluate(Plan(np.ones((6, 4), bool), np.full((6, 4), 8 / 6), np.ones((6, 4))))
    assert full.F[0, 0] == pytest.approx(8 * (1.0 + 1.1 + 1.4 + 1.8) + 24 * 0.5)
    # Cheapest feasible plan of MODEL.md: everything on S1 with just enough CPU (~6.45).
    exist = np.zeros((6, 4), bool)
    exist[:, 0] = True
    cpu = np.zeros((6, 4))
    cpu[:, 0] = np.maximum(0.5, ev.lam * ev.v / (0.95 * ev.k) + 1e-6)
    cheap = ev.evaluate(Plan(exist, cpu, np.ones((6, 4))))
    assert cheap.violation[0] == 0
    assert cheap.F[0, 0] == pytest.approx(6.45, abs=0.01)
    assert cheap.F[0, 2] == pytest.approx(0.05)


def test_feasible_costs_never_exceed_the_maximum(base):
    ev = Evaluator(base)
    out = ev.evaluate_genes(np.random.default_rng(9).random((2000, ev.n_genes)))
    assert (out.F[out.feasible, 0] <= 54.4 + 1e-9).all()
    assert ((out.F[:, 2] >= 0) & (out.F[:, 2] <= 1)).all()


# ------------------------------------------------------------- genome helpers
def test_encode_decode_round_trip(base):
    ev = Evaluator(base)
    p = simple_rule_plan(ev)
    back = ev.decode(ev.encode(p))
    np.testing.assert_array_equal(back.exist, p.exist)
    np.testing.assert_allclose(np.where(p.exist, back.cpu, 0), p.cpu)
    np.testing.assert_allclose(ev.evaluate(back).F, ev.evaluate(p).F)


def test_wrong_genome_length_is_rejected(base):
    with pytest.raises(ValueError):
        Evaluator(base).decode(np.zeros(10))


def test_detail_breakdown(base):
    ev = Evaluator(base)
    d = ev.detail(simple_rule_plan(ev))
    assert d["feasible"] and len(d["replicas"]) == 12
    assert d["cost"] == pytest.approx(16.07, abs=0.01)
    assert all(0 < r["utilization"] < 0.95 for r in d["replicas"])
    assert sum(s["replicas"] for s in d["servers"]) == 12


# ------------------------------------------------------------------ any size
def test_works_for_larger_scenarios():
    rng = np.random.default_rng(0)
    sc = make_scenario(
        k=rng.uniform(60, 120, 12),
        v=rng.uniform(0.1, 1.0, 12),
        price=rng.uniform(1.0, 2.0, 8),
        avail=rng.uniform(0.95, 0.999, 8),
        cap=[16] * 8,
    )
    ev, ref = Evaluator(sc), reference_for(sc)
    assert ev.n_genes == 288 and len(ev.state_prob) == 256
    assert ev.state_prob.sum() == pytest.approx(1.0)
    X = rng.random((20, ev.n_genes))
    out = ev.evaluate_genes(X)
    for x, f in zip(X, out.F, strict=True):
        np.testing.assert_allclose(f, ref.evaluate_vector(x)[:3], rtol=1e-10, atol=1e-12)
