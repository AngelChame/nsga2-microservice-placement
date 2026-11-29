"""Initial genomes (D38). The same sampler feeds the NSGA-II's first population and the
random search, so the comparison between them stays fair (same distribution, same budget).

* ``uniform``: every gene uniform in [0, 1]. Each replica exists with probability 1/2 and
  CPU genes average the middle of the range, so almost every plan has about half of the
  pairs filled with mid-sized replicas.
* ``varied`` (default): each genome first draws its own replica density and its own CPU
  scale, both uniform in [0, 1]. The population then spans sparse and dense plans, with
  small and large replicas, including dense low-CPU plans that fit many replicas on every
  server, which is where the most available plans live.
"""

from __future__ import annotations

import numpy as np

from microgen.evaluator import FloatArray

SAMPLERS = ("varied", "uniform")


def sample(name: str, rng: np.random.Generator, n: int, S: int, M: int) -> FloatArray:
    pairs = S * M
    X = rng.random((n, 3 * pairs))
    if name == "uniform":
        return X
    if name != "varied":
        raise ValueError(f"muestreo desconocido: {name}")
    density = rng.random((n, 1))
    cpu_scale = rng.random((n, 1))
    present = rng.random((n, pairs)) < density
    u = rng.random((n, pairs))
    X[:, :pairs] = np.where(present, 0.5 + 0.5 * u, 0.5 * u)
    X[:, pairs : 2 * pairs] *= cpu_scale
    return X
