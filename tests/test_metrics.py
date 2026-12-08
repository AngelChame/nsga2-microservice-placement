import numpy as np
import pytest
from pymoo.indicators.hv import HV

from microgen.evaluator import Evaluator
from microgen.metrics import (
    Reference,
    aptitud,
    coverage,
    extremes,
    hypervolume_2d,
    hypervolume_3d,
    knee_point,
    nondominated,
    nondominated_mask,
    transform,
)


def test_hypervolume_2d_by_hand():
    F = np.array([[1.0, 3.0], [2.0, 2.0], [3.0, 1.0]])
    # staircase under ref (4, 4): 3x1 + 2x1 + 1x1
    assert hypervolume_2d(F, [4, 4]) == pytest.approx(6.0)
    # dominated and out-of-box points add nothing
    G = np.vstack([F, [[3.5, 3.5], [5.0, 0.5]]])
    assert hypervolume_2d(G, [4, 4]) == pytest.approx(6.0)
    assert hypervolume_2d(np.empty((0, 2)), [4, 4]) == 0.0


def test_hypervolume_3d_by_hand():
    assert hypervolume_3d(np.array([[0.0, 0.0, 0.0]]), [1, 2, 3]) == pytest.approx(6.0)
    F = np.array([[0.0, 0.0, 0.5], [0.5, 0.5, 0.0]])
    # union of a 1x1x0.5 box and a 0.5x0.5x1 box overlapping in 0.5x0.5x0.5
    assert hypervolume_3d(F, [1, 1, 1]) == pytest.approx(0.5 + 0.25 - 0.125)


@pytest.mark.parametrize("seed", range(4))
def test_hypervolumes_match_pymoo(seed):
    rng = np.random.default_rng(seed)
    F = rng.random((60, 3))
    ref = np.array([1.1, 1.1, 1.1])
    assert hypervolume_3d(F, ref) == pytest.approx(HV(ref_point=ref)(F), rel=1e-10)
    assert hypervolume_2d(F[:, :2], ref[:2]) == pytest.approx(
        HV(ref_point=ref[:2])(F[:, :2]), rel=1e-10
    )


def test_nondominated():
    F = np.array([[1, 1, 1], [2, 2, 2], [0, 3, 1], [1, 1, 1]], dtype=float)
    assert nondominated_mask(F).tolist() == [True, False, True, True]
    assert len(nondominated(F)) == 3


def test_coverage():
    A = np.array([[1.0, 1, 1]])
    B = np.array([[1.0, 1, 1], [2.0, 2, 2], [0.0, 5, 5]])
    assert coverage(A, B) == pytest.approx(2 / 3)  # weak dominance counts equal points
    assert coverage(B, A) == pytest.approx(1.0)
    assert coverage(A, np.empty((0, 3))) == 0.0


def test_knee_and_extremes():
    F = np.array([[1.0, 100, 1e-2], [5.0, 40, 1e-3], [20.0, 30, 1e-6], [8.0, 35, 1e-4]])
    ex = extremes(F)
    assert ex == {"cheapest": 0, "fastest": 2, "most_available": 2}
    assert knee_point(F) in (1, 3)
    with pytest.raises(ValueError):
        knee_point(np.empty((0, 3)))


def test_reference_normalizes_into_unit_box(base):
    ev = Evaluator(base)
    ref = Reference.for_evaluator(ev)
    assert ref.nadir[0] == pytest.approx(54.4)
    out = ev.evaluate_genes(np.random.default_rng(0).random((3000, ev.n_genes)))
    F = out.F[out.feasible]
    N = ref.normalize(transform(F))
    assert (N[:, 0] >= 0).all() and (N[:, 0] <= 1).all()
    assert (N[:, 2] >= 0).all() and (N[:, 2] <= 1).all()
    assert 0 < ref.hv3d(nondominated(F)) < 1
    assert ref.hv2d(np.empty((0, 3))) == 0.0


# ------------------------------------------------------------- aptitud (producto)
def test_aptitud_by_hand():
    # nueves = 3, costo = costo_ref, latencia = latencia_ref -> 3 × 1/2 × 1/2
    F = np.array([[10.0, 1000.0, 1e-3]])
    assert aptitud(F, cost_ref=10.0)[0] == pytest.approx(0.75)
    # costo 0 y latencia 0 -> solo quedan los nueves (1 + 0 nunca divide entre cero)
    assert aptitud(np.array([[0.0, 0.0, 1e-4]]), cost_ref=10.0)[0] == pytest.approx(4.0)


def test_aptitud_floor_infeasible_and_bad_refs():
    F = np.array([[1.0, 50.0, 0.0], [1.0, 50.0, 1.0], [1.0, 50.0, 1e-3]])
    a = aptitud(F, np.array([0.0, 0.0, 0.5]), cost_ref=10.0, unav_floor=1e-8)
    assert np.isfinite(a).all()
    assert a[0] == pytest.approx(8 / 1.1 / 1.05)  # indisponibilidad 0 se topa en el piso
    assert a[1] == 0.0  # disponibilidad 0 -> 0 nueves
    assert a[2] == 0.0  # rompe una restricción
    with pytest.raises(ValueError):
        aptitud(F, cost_ref=0.0)


def test_aptitud_is_monotone_so_its_best_is_on_the_front(base):
    ev = Evaluator(base)
    ref = Reference.for_evaluator(ev)
    out = ev.evaluate_genes(np.random.default_rng(1).random((2000, ev.n_genes)))
    F = out.F[out.feasible]
    a = ref.aptitud(F)
    assert (a > 0).all()
    # mejorar cualquier objetivo nunca baja la aptitud
    better = F * np.array([0.9, 0.9, 0.5])
    assert (ref.aptitud(better) >= a).all()
    # el mejor por aptitud no lo domina nadie
    assert nondominated_mask(F)[np.argmax(a)]
