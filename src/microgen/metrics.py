"""Quality metrics for sets of plans: dominance, hypervolume (2D and 3D), coverage, knee point.

All objectives are minimized. Unavailability spans many orders of magnitude (1e-2 to 1e-8),
so the 3D metrics use ``log10(unavailability)`` as third axis ("nines" with a minus sign);
otherwise every plan above 99.9 % would look identical.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np

from microgen.evaluator import BoolArray, Evaluator, FloatArray

#: Floor applied to unavailability before taking logarithms.
UNAVAILABILITY_FLOOR = 1e-12
#: Latency (ms) of the reference point: plans slower than this add no hypervolume.
LATENCY_REFERENCE_MS = 1000.0
#: How availability enters the product fitness: as nines (-log10 unavailability) or as a
#: percentage (100 × (1 - unavailability)).
AVAILABILITY_MODES = ("nueves", "porcentaje")


def transform(F: FloatArray) -> FloatArray:
    """(cost, latency_ms, unavailability) -> (cost, latency_ms, log10 unavailability)."""
    T = np.array(F, dtype=float, copy=True)
    T[:, 2] = np.log10(np.maximum(T[:, 2], UNAVAILABILITY_FLOOR))
    return T


def nondominated_mask(F: FloatArray) -> BoolArray:
    """True for the points of F that no other point Pareto-dominates (duplicates are kept)."""
    F = np.asarray(F, dtype=float)
    if len(F) == 0:
        return np.zeros(0, dtype=bool)
    le = (F[:, None, :] <= F[None, :, :]).all(axis=2)
    lt = (F[:, None, :] < F[None, :, :]).any(axis=2)
    return np.asarray(~(le & lt).any(axis=0))


def nondominated(F: FloatArray) -> FloatArray:
    F = np.asarray(F, dtype=float)
    return F[nondominated_mask(F)]


def hypervolume_2d(F: FloatArray, ref: FloatArray) -> float:
    """Area dominated by the points of F (2 columns) and bounded by the reference point."""
    P = np.asarray(F, dtype=float)[:, :2]
    r = np.asarray(ref, dtype=float)[:2]
    P = P[(r > P).all(axis=1)]
    if len(P) == 0:
        return 0.0
    P = P[np.lexsort((P[:, 1], P[:, 0]))]  # by x, then y
    y = P[:, 1]
    best_before = np.r_[r[1], np.minimum.accumulate(y)[:-1]]
    gain = y < best_before  # points that lower the staircase
    return float(((r[0] - P[:, 0]) * (best_before - y))[gain].sum())


def hypervolume_3d(F: FloatArray, ref: FloatArray) -> float:
    """Volume dominated by F (3 columns) within the reference box: slices along the 3rd axis."""
    P = np.asarray(F, dtype=float)[:, :3]
    r = np.asarray(ref, dtype=float)[:3]
    P = P[(r > P).all(axis=1)]
    if len(P) == 0:
        return 0.0
    P = P[np.argsort(P[:, 2], kind="stable")]
    volume = 0.0
    for i in range(len(P)):
        z_next = P[i + 1, 2] if i + 1 < len(P) else r[2]
        if z_next > P[i, 2]:
            volume += hypervolume_2d(P[: i + 1, :2], r[:2]) * (z_next - P[i, 2])
    return float(volume)


@dataclass(frozen=True)
class AptitudConfig:
    """Scales of the product fitness (see :func:`aptitud`). It only changes the report metric:
    NSGA-II never reads it.

    * ``cost_ref``: cost that counts as "1"; ``None`` = the most expensive plan of the scenario;
    * ``latency_ref``: latency (ms) that counts as "1";
    * ``availability``: ``"nueves"`` or ``"porcentaje"``.
    """

    cost_ref: float | None = None
    latency_ref: float = LATENCY_REFERENCE_MS
    availability: str = "nueves"

    def __post_init__(self) -> None:
        if self.cost_ref is not None and not self.cost_ref > 0:
            raise ValueError("el costo de referencia de la aptitud debe ser mayor que 0")
        if not self.latency_ref > 0:
            raise ValueError("la latencia de referencia de la aptitud debe ser mayor que 0")
        if self.availability not in AVAILABILITY_MODES:
            raise ValueError(f"disponibilidad de la aptitud: usa {' o '.join(AVAILABILITY_MODES)}")


@dataclass(frozen=True)
class Reference:
    """Reference and ideal points of a scenario, used to normalize hypervolumes to [0, 1].

    * cost: from 0 to the most expensive possible plan (every server full, every replica);
    * latency: from 0 to ``LATENCY_REFERENCE_MS``;
    * log10 unavailability: from the best possible (a replica on every server) to 0 (=100 %).
    """

    ideal: FloatArray  # transformed space
    nadir: FloatArray  # transformed space (reference point)
    apt: AptitudConfig = field(default_factory=AptitudConfig)

    @classmethod
    def for_evaluator(cls, ev: Evaluator, apt: AptitudConfig | None = None) -> Reference:
        max_cost = float((ev.cap * ev.price).sum() + ev.fixed * ev.S * ev.M)
        best_unav = float(np.prod(1.0 - ev.avail))
        ideal = np.array([0.0, 0.0, np.log10(max(best_unav, UNAVAILABILITY_FLOOR))])
        nadir = np.array([max_cost, LATENCY_REFERENCE_MS, 0.0])
        return cls(ideal, nadir, apt or AptitudConfig())

    def normalize(self, T: FloatArray) -> FloatArray:
        return np.asarray((T - self.ideal) / (self.nadir - self.ideal))

    def hv2d(self, F: FloatArray) -> float:
        """Normalized hypervolume of cost-latency, in [0, 1]."""
        if len(F) == 0:
            return 0.0
        N = self.normalize(transform(np.asarray(F, dtype=float)))
        return hypervolume_2d(N[:, :2], np.ones(2))

    def hv3d(self, F: FloatArray) -> float:
        """Normalized hypervolume of cost, latency and log10 unavailability, in [0, 1]."""
        if len(F) == 0:
            return 0.0
        N = self.normalize(transform(np.asarray(F, dtype=float)))
        return hypervolume_3d(N, np.ones(3))

    def aptitud_params(self) -> dict[str, Any]:
        """Scales actually used by :meth:`aptitud` (defaults resolved), as stored in a run."""
        return {
            "cost_ref": float(self.nadir[0]) if self.apt.cost_ref is None else self.apt.cost_ref,
            "latency_ref": self.apt.latency_ref,
            "availability": self.apt.availability,
            "unav_floor": float(10.0 ** self.ideal[2]),
        }

    def aptitud(self, F: FloatArray, violation: FloatArray | None = None) -> FloatArray:
        """Product fitness of the course (see :func:`aptitud`), with this run's scales."""
        p = self.aptitud_params()
        return aptitud(
            F,
            violation,
            cost_ref=p["cost_ref"],
            latency_ref=p["latency_ref"],
            unav_floor=p["unav_floor"],
            availability=p["availability"],
        )


def aptitud(
    F: FloatArray,
    violation: FloatArray | None = None,
    *,
    cost_ref: float,
    latency_ref: float = LATENCY_REFERENCE_MS,
    unav_floor: float = UNAVAILABILITY_FLOOR,
    availability: str = "nueves",
) -> FloatArray:
    """Product fitness required by the course: one number per plan, the larger the better.

    ``Aptitud = nueves × 1/(1 + costo/costo_ref) × 1/(1 + latencia/latencia_ref)``

    * ``nueves = -log10(max(indisponibilidad, unav_floor))`` is the maximized objective
      (availability). The floor is the best unavailability the scenario allows, so it is
      never infinite. With ``availability="porcentaje"`` the first factor is
      ``100 × (1 - indisponibilidad)`` instead: 99 % and 99.999 % then weigh almost the same.
    * Cost and latency are minimized, so they enter as ``1/(1 + O)``. Each one is divided
      by its reference first, so neither scale (about 10 to 50 against 40 to 300 ms)
      swamps the other, and ``1 + O >= 1`` never divides by zero.
    * A plan that breaks a restriction (``violation > 0``) gets 0.

    It is a report metric: NSGA-II never reads it, so selection does not change.
    """
    F = np.asarray(F, dtype=float).reshape(-1, 3)
    if cost_ref <= 0 or latency_ref <= 0 or not 0 < unav_floor < 1:
        raise ValueError("referencias de aptitud fuera de rango")
    if availability == "nueves":
        disp = -np.log10(np.clip(F[:, 2], unav_floor, 1.0))
    elif availability == "porcentaje":
        disp = 100.0 * (1.0 - np.clip(F[:, 2], 0.0, 1.0))
    else:
        raise ValueError(f"disponibilidad de la aptitud: usa {' o '.join(AVAILABILITY_MODES)}")
    a = disp / (1.0 + F[:, 0] / cost_ref) / (1.0 + F[:, 1] / latency_ref)
    if violation is not None:
        a = np.where(np.asarray(violation, dtype=float) > 0, 0.0, a)
    return np.asarray(a)


def coverage(A: FloatArray, B: FloatArray) -> float:
    """C(A, B): fraction of B weakly dominated by some point of A (Zitzler's C-metric)."""
    A, B = np.asarray(A, dtype=float), np.asarray(B, dtype=float)
    if len(B) == 0:
        return 0.0
    if len(A) == 0:
        return 0.0
    weak = (A[:, None, :] <= B[None, :, :]).all(axis=2)
    return float(weak.any(axis=0).mean())


def knee_point(F: FloatArray) -> int:
    """Index of the best compromise: closest point to the ideal after normalizing the front.

    Each objective is scaled to [0, 1] over the given front (unavailability in log10), and
    the point with the smallest Euclidean distance to (0, 0, 0) is returned (D19).
    """
    F = np.asarray(F, dtype=float)
    if len(F) == 0:
        raise ValueError("el frente está vacío")
    T = transform(F)
    lo, hi = T.min(axis=0), T.max(axis=0)
    span = np.where(hi - lo > 0, hi - lo, 1.0)
    N = (T - lo) / span
    return int(np.argmin(np.sqrt((N**2).sum(axis=1))))


def extremes(F: FloatArray) -> dict[str, int]:
    """Indices of the cheapest, fastest and most available plans (ties broken by cost)."""
    F = np.asarray(F, dtype=float)
    if len(F) == 0:
        raise ValueError("el frente está vacío")
    return {
        "cheapest": int(np.lexsort((F[:, 1], F[:, 0]))[0]),
        "fastest": int(np.lexsort((F[:, 0], F[:, 1]))[0]),
        "most_available": int(np.lexsort((F[:, 0], F[:, 2]))[0]),
    }
