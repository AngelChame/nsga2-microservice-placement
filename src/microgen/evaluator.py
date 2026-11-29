"""Evaluation of deployment plans: cost, latency, unavailability and constraint violation.

This module is the single source of truth of the model (see ``docs/modelo.md``).

Genome
------
A plan is a vector of ``3*S*M`` reals in [0, 1], read as three S x M matrices
(presence, CPU, traffic weight), in that order and row-major by service:

* presence ``x_ij``: replica of service i on server j exists if ``x_ij >= 0.5``;
* CPU ``c_ij``: ``cpu_min + (cpu_max - cpu_min) * gene``;
* traffic weight ``w_ij``: normalized among the existing replicas of service i.

Repair: when decoding, a service without replicas gets one on the server with the
largest presence gene. ``evaluate`` itself does not repair: a plan passed to it with a
service without replicas is reported as a violation.

Objectives (all minimized): cost, mean end-to-end latency in ms, unavailability.
Constraint violation is 0 for a feasible plan and grows with the excess otherwise.
Everything is vectorized over a population: arrays carry a leading axis of size N.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
from numpy.typing import NDArray

from microgen.scenario import Scenario

FloatArray = NDArray[np.float64]
BoolArray = NDArray[np.bool_]
ArrayLike2D = Any  # genomes: anything numpy can turn into a (N, n_genes) or (n_genes,) array

#: Latency (ms) charged to an overloaded replica, where the M/M/1 formula is not valid.
OVERLOAD_LATENCY_MS = 1e4
#: Added to weights so that a replica with weight 0 still receives a tiny share.
WEIGHT_EPS = 1e-9
#: Presence threshold of the genome.
PRESENCE_THRESHOLD = 0.5


@dataclass(frozen=True)
class Plan:
    """A decoded deployment plan (arrays shaped (N, S, M), or (S, M) for a single plan)."""

    exist: BoolArray
    cpu: FloatArray
    weight: FloatArray


@dataclass(frozen=True)
class Evaluation:
    """Objectives ``F`` (N, 3) = cost, latency_ms, unavailability; ``violation`` (N,)."""

    F: FloatArray
    violation: FloatArray

    @property
    def feasible(self) -> BoolArray:
        return np.asarray(self.violation <= 0.0)


class Evaluator:
    """Evaluates plans of one scenario. Cheap to build; reuse it for many evaluations."""

    def __init__(self, scenario: Scenario) -> None:
        self.scenario = scenario
        self.S, self.M = scenario.S, scenario.M
        self.n_genes = scenario.n_genes
        self.k = np.array([s.k for s in scenario.services], dtype=float)
        self.v = np.array([s.v for s in scenario.services], dtype=float)
        self.price = np.array([s.price for s in scenario.servers], dtype=float)
        self.avail = np.array([s.availability for s in scenario.servers], dtype=float)
        self.cap = np.array([s.capacity for s in scenario.servers], dtype=float)
        self.lam = scenario.traffic
        self.fixed = scenario.fixed_cost
        self.net = scenario.network_latency_ms
        self.ucap = scenario.max_utilization
        self.cpu_min, self.cpu_max = scenario.cpu_min, scenario.cpu_max

        # All 2^M up/down states of the servers and their probabilities (independent failures).
        states = (np.arange(2**self.M)[:, None] >> np.arange(self.M)[None, :]) & 1
        self.up_states: BoolArray = states.astype(bool)  # (2^M, M), True = server up
        self.state_prob: FloatArray = np.prod(
            np.where(self.up_states, self.avail, 1.0 - self.avail), axis=1
        )

    # ------------------------------------------------------------------ genome
    def decode(self, X: ArrayLike2D) -> Plan:
        """Genes (N, 3*S*M) or (3*S*M,) -> Plan with arrays (N, S, M) or (S, M)."""
        x = np.asarray(X, dtype=float)
        single = x.ndim == 1
        x = np.atleast_2d(x)
        if x.shape[1] != self.n_genes:
            raise ValueError(f"se esperaban {self.n_genes} genes, llegaron {x.shape[1]}")
        g = x.reshape(-1, 3, self.S, self.M)
        exist = g[:, 0] >= PRESENCE_THRESHOLD
        empty = ~exist.any(axis=2)  # (N, S) services without replicas
        if empty.any():
            n_idx, s_idx = np.nonzero(empty)
            exist[n_idx, s_idx, np.argmax(g[n_idx, 0, s_idx], axis=1)] = True
        cpu = self.cpu_min + (self.cpu_max - self.cpu_min) * g[:, 1]
        weight = g[:, 2].copy()
        if single:
            return Plan(exist[0], cpu[0], weight[0])
        return Plan(exist, cpu, weight)

    def encode(self, plan: Plan) -> FloatArray:
        """Plan -> genes that decode back to the same plan (inverse of ``decode``)."""
        single = plan.exist.ndim == 2
        exist, cpu, weight = plan.exist, plan.cpu, plan.weight
        if single:
            exist, cpu, weight = exist[None], cpu[None], weight[None]
        presence = np.where(exist, 0.75, 0.25)
        cpu_gene = np.clip((cpu - self.cpu_min) / (self.cpu_max - self.cpu_min), 0.0, 1.0)
        cpu_gene = np.where(exist, cpu_gene, 0.0)
        w_gene = np.where(exist, np.clip(weight, 0.0, 1.0), 0.0)
        genes = np.stack([presence, cpu_gene, w_gene], axis=1).reshape(len(exist), -1)
        return genes[0] if single else genes

    # -------------------------------------------------------------- objectives
    def traffic_fractions(self, exist: BoolArray, weight: FloatArray) -> FloatArray:
        """Share of each service's traffic served by each replica (rows sum to 1, or 0)."""
        frac = np.where(exist, weight + WEIGHT_EPS, 0.0)
        total = frac.sum(axis=-1, keepdims=True)
        return np.divide(frac, total, out=np.zeros_like(frac), where=total > 0)

    def evaluate(self, plan: Plan) -> Evaluation:
        exist = np.asarray(plan.exist, dtype=bool)
        single = exist.ndim == 2
        if single:
            exist = exist[None]
        cpu = np.asarray(plan.cpu, dtype=float).reshape(exist.shape)
        weight = np.asarray(plan.weight, dtype=float).reshape(exist.shape)

        cpu = np.where(exist, cpu, 0.0)
        frac = self.traffic_fractions(exist, weight)

        # Constraints: at least one replica per service, CPU capacity per server.
        no_replica = (~exist.any(axis=2)).sum(axis=1).astype(float)
        over_capacity = np.maximum(cpu.sum(axis=1) - self.cap, 0.0).sum(axis=1)

        cost = (cpu * self.price).sum(axis=(1, 2)) + self.fixed * exist.sum(axis=(1, 2))

        # M/M/1 queue per replica: lambda = traffic share, mu = k * CPU.
        lam = self.lam * self.v[:, None] * frac
        mu = self.k[:, None] * cpu
        overloaded = exist & (lam >= self.ucap * mu)
        safe_mu = np.where(exist, mu, 1.0)
        over_util = np.where(overloaded, (lam - self.ucap * safe_mu) / safe_mu, 0.0).sum(
            axis=(1, 2)
        )
        stable = exist & ~overloaded
        wait = np.zeros_like(mu)
        np.divide(1000.0, mu - lam, out=wait, where=stable)
        wait = np.where(overloaded, OVERLOAD_LATENCY_MS, wait)
        latency = (self.v[:, None] * frac * wait).sum(axis=(1, 2))

        # Network: the entry service (index 0) calls every other service once per visit.
        if self.S > 1:
            same = (frac[:, :1, :] * frac[:, 1:, :]).sum(axis=2)  # (N, S-1)
            mass = frac[:, :1, :].sum(axis=2) * frac[:, 1:, :].sum(axis=2)
            latency = latency + (self.v[1:] * (mass - same)).sum(axis=1) * self.net

        # Unavailability: probability of the states where some service has no live replica.
        alive = exist.astype(np.int8) @ self.up_states.T.astype(np.int8)  # (N, S, 2^M)
        system_up = (alive > 0).all(axis=1)  # (N, 2^M)
        unavailability = (~system_up * self.state_prob).sum(axis=1)

        F = np.stack([cost, latency, unavailability], axis=1)
        violation = no_replica + over_capacity + over_util
        if single:
            return Evaluation(F[0:1], violation[0:1])
        return Evaluation(F, violation)

    def evaluate_genes(self, X: ArrayLike2D) -> Evaluation:
        """Decode (with repair) and evaluate a population of genomes."""
        x = np.atleast_2d(np.asarray(X, dtype=float))
        return self.evaluate(self.decode(x))

    # ------------------------------------------------------------------ detail
    def detail(self, plan: Plan) -> dict[str, Any]:
        """Per-replica and per-server breakdown of one plan, for tables and the UI."""
        if plan.exist.ndim != 2:
            raise ValueError("detail() recibe un solo plan (arreglos S x M)")
        ev = self.evaluate(plan)
        exist = plan.exist
        cpu = np.where(exist, plan.cpu, 0.0)
        frac = self.traffic_fractions(exist, plan.weight)
        lam = self.lam * self.v[:, None] * frac
        mu = self.k[:, None] * cpu
        replicas = []
        for i, j in zip(*np.nonzero(exist), strict=True):
            rho = lam[i, j] / mu[i, j]
            overloaded = lam[i, j] >= self.ucap * mu[i, j]
            replicas.append(
                {
                    "service": int(i),
                    "server": int(j),
                    "cpu": float(cpu[i, j]),
                    "traffic_share": float(frac[i, j]),
                    "arrival_rate": float(lam[i, j]),
                    "service_rate": float(mu[i, j]),
                    "utilization": float(rho),
                    "latency_ms": float(
                        OVERLOAD_LATENCY_MS if overloaded else 1000.0 / (mu[i, j] - lam[i, j])
                    ),
                    "overloaded": bool(overloaded),
                }
            )
        used = cpu.sum(axis=0)
        return {
            "cost": float(ev.F[0, 0]),
            "latency_ms": float(ev.F[0, 1]),
            "unavailability": float(ev.F[0, 2]),
            "availability": float(1.0 - ev.F[0, 2]),
            "violation": float(ev.violation[0]),
            "feasible": bool(ev.violation[0] <= 0.0),
            "replicas": replicas,
            "servers": [
                {
                    "server": j,
                    "cpu_used": float(used[j]),
                    "capacity": float(self.cap[j]),
                    "usage": float(used[j] / self.cap[j]),
                    "replicas": int(exist[:, j].sum()),
                }
                for j in range(self.M)
            ],
        }
