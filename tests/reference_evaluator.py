"""Scalar reference evaluator, kept verbatim in logic from the version verified by hand
(MODEL.md cases A-E and the simple-rule plan, cross-checked against the JS prototype).

The vectorized ``microgen.evaluator`` must agree with it on any plan.
"""

import itertools

import numpy as np


class ReferenceModel:
    def __init__(self, k, v, price, avail, cap, fixed=0.5, lam=80.0, net=25.0, ucap=0.95, pen=1e4):
        self.k, self.v = np.array(k, float), np.array(v, float)
        self.price, self.avail = np.array(price, float), np.array(avail, float)
        self.cap = np.array(cap, float)
        self.fixed, self.lam, self.net, self.ucap, self.pen = fixed, lam, net, ucap, pen
        self.S, self.M = len(k), len(price)
        self.states = []
        for st in itertools.product([0, 1], repeat=self.M):
            p = np.prod([self.avail[j] if st[j] else 1 - self.avail[j] for j in range(self.M)])
            self.states.append((np.array(st, bool), p))

    def decode(self, x):
        x = np.asarray(x).reshape(3, self.S, self.M)
        exist = x[0] >= 0.5
        cpu = 0.5 + 3.5 * x[1]
        w = x[2]
        for i in range(self.S):
            if not exist[i].any():
                exist[i, np.argmax(x[0, i])] = True
        return exist, cpu, w

    def evaluate(self, exist, cpu, w):
        cpu = np.where(exist, cpu, 0.0)
        frac = np.where(exist, w + 1e-9, 0.0)
        frac = frac / frac.sum(axis=1, keepdims=True)
        viol = float(np.maximum(cpu.sum(axis=0) - self.cap, 0).sum())
        cost = float((cpu * self.price).sum() + self.fixed * exist.sum())
        lat = 0.0
        for i in range(self.S):
            lam_i = self.lam * self.v[i]
            for j in range(self.M):
                if not exist[i, j]:
                    continue
                lr, mu = lam_i * frac[i, j], self.k[i] * cpu[i, j]
                if lr >= self.ucap * mu:
                    viol += (lr - self.ucap * mu) / mu
                    lat += self.v[i] * frac[i, j] * self.pen
                else:
                    lat += self.v[i] * frac[i, j] * 1000.0 / (mu - lr)
        for i in range(1, self.S):
            pdiff = sum(
                frac[0, a] * frac[i, b] for a in range(self.M) for b in range(self.M) if a != b
            )
            lat += self.v[i] * pdiff * self.net
        unav = 0.0
        for up, p in self.states:
            if not all((exist[i] & up).any() for i in range(self.S)):
                unav += p
        return cost, float(lat), float(unav), viol

    def evaluate_vector(self, x):
        return self.evaluate(*self.decode(x))
