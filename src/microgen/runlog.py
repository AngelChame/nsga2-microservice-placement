"""Run files: every generation of a run, stored as JSON so it can be replayed exactly.

Format ``microgen-run`` version 1::

    {
      "format": "microgen-run", "version": 1,
      "meta": {microgen_version, created_utc, git_commit, algorithm, config, scenario,
               aptitud (scales of the product fitness), evaluations, generations, elapsed_s},
      "generations": [
        {"gen": 0, "evaluations": 100,
         "stats": {n_feasible, front_size, best: [3], mean: [3], min_violation,
                   archive_size, hv2d, hv3d (of the archive), picks (in the population): {...},
                   aptitud_best, aptitud_mean (product fitness of the course)},
         "F": [[cost, latency_ms, unavailability], ...],   # one row per individual
         "violation": [...], "rank": [...]}
        ...
      ],
      "final": {"X": [[genes...], ...],                    # genes of the last population
                "archive_X": [...], "archive_F": [...]}     # every non-dominated plan found
    }

Only the last population keeps its genes, to keep files small. Any earlier population can
be rebuilt bit for bit by running again with the stored scenario, configuration and seed.
"""

from __future__ import annotations

import json
import math
import subprocess
import time
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

from microgen import __version__
from microgen.evaluator import Evaluator
from microgen.metrics import AptitudConfig, Reference, extremes, knee_point
from microgen.nsga2 import Generation
from microgen.scenario import Scenario

FORMAT = "microgen-run"
VERSION = 1
SIGNIFICANT_DIGITS = 7


def _round(x: float) -> float | None:
    """Round to a fixed number of significant digits; NaN/inf become None (valid JSON)."""
    if not math.isfinite(x):
        return None
    return float(f"{x:.{SIGNIFICANT_DIGITS}g}")


def _rows(a: np.ndarray) -> list[list[float | None]]:
    return [[_round(float(v)) for v in row] for row in a]


def generation_stats(gen: Generation, reference: Reference | None = None) -> dict[str, Any]:
    """Summary of a generation. With a reference point it also carries the normalized
    hypervolumes of the current front, the product fitness (best and mean of the valid plans)
    and the population indices of the picks (balanced = knee point, cheapest, fastest, most
    available, aptitud = highest product fitness)."""
    feas = gen.feasible
    F = gen.F[feas]
    stats: dict[str, Any] = {
        "n_feasible": int(feas.sum()),
        "front_size": int(gen.front_mask.sum()),
        "best": [_round(float(v)) for v in np.min(F, axis=0)] if len(F) else [None] * 3,
        "mean": [_round(float(v)) for v in np.mean(F, axis=0)] if len(F) else [None] * 3,
        "min_violation": _round(float(np.min(gen.violation))),
    }
    if reference is not None:
        idx = np.flatnonzero(gen.front_mask)
        front = gen.F[idx]
        stats["archive_size"] = len(gen.archive_F)
        stats["hv2d"] = _round(reference.hv2d(gen.archive_F))
        stats["hv3d"] = _round(reference.hv3d(gen.archive_F))
        A = reference.aptitud(gen.F, gen.violation)
        stats["aptitud_best"] = _round(float(np.max(A[feas]))) if feas.any() else None
        stats["aptitud_mean"] = _round(float(np.mean(A[feas]))) if feas.any() else None
        if len(idx):
            picks = {k: int(idx[v]) for k, v in extremes(front).items()}
            picks["balanced"] = int(idx[knee_point(front)])
            picks["aptitud"] = int(np.argmax(A))
            stats["picks"] = picks
        else:
            stats["picks"] = None
    return stats


def generation_record(gen: Generation, reference: Reference | None = None) -> dict[str, Any]:
    return {
        "gen": gen.index,
        "evaluations": gen.evaluations,
        "stats": generation_stats(gen, reference),
        "F": _rows(gen.F),
        "violation": [_round(float(v)) for v in gen.violation],
        "rank": [int(r) for r in gen.rank],
    }


def git_commit() -> str | None:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            timeout=5,
            cwd=Path(__file__).resolve().parent,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if out.returncode != 0:
        return None
    return out.stdout.strip() or None


@dataclass
class RunRecorder:
    """Consumes generations (passing them through) and builds the run document."""

    scenario: Scenario
    config: dict[str, Any]
    algorithm: str = "nsga2"
    generations: list[dict[str, Any]] = field(default_factory=list)
    last: Generation | None = None
    _start: float = field(default_factory=time.perf_counter)
    aptitud: AptitudConfig = field(default_factory=AptitudConfig)
    reference: Reference = field(init=False)

    def __post_init__(self) -> None:
        self.reference = Reference.for_evaluator(Evaluator(self.scenario), self.aptitud)

    def record(self, gens: Iterable[Generation]) -> Iterator[Generation]:
        for gen in gens:
            self.generations.append(generation_record(gen, self.reference))
            self.last = gen
            yield gen

    def document(self) -> dict[str, Any]:
        if self.last is None:
            raise RuntimeError("no se registró ninguna generación")
        return {
            "format": FORMAT,
            "version": VERSION,
            "meta": {
                "microgen_version": __version__,
                "created_utc": datetime.now(UTC).isoformat(timespec="seconds"),
                "git_commit": git_commit(),
                "algorithm": self.algorithm,
                "config": self.config,
                "scenario": self.scenario.to_dict(),
                "aptitud": self.reference.aptitud_params(),
                "evaluations": self.last.evaluations,
                "generations": self.last.index,
                "elapsed_s": round(time.perf_counter() - self._start, 3),
            },
            "generations": self.generations,
            # Full precision: rounding a presence gene could move it across 0.5.
            "final": {
                "X": self.last.X.tolist(),
                "archive_X": self.last.archive_X.tolist(),
                "archive_F": self.last.archive_F.tolist(),
            },
        }


def save_run(document: dict[str, Any], path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(document, fh, ensure_ascii=False, separators=(",", ":"))
    return path


def load_run(path: str | Path) -> dict[str, Any]:
    with Path(path).open(encoding="utf-8") as fh:
        doc: dict[str, Any] = json.load(fh)
    if doc.get("format") != FORMAT or doc.get("version") != VERSION:
        raise ValueError(f"{path}: no es un archivo {FORMAT} v{VERSION}")
    return doc
