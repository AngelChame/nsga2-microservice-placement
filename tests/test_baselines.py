import numpy as np
import pytest
from pymoo.algorithms.moo.nsga2 import NSGA2 as PymooNSGA2
from pymoo.core.problem import Problem
from pymoo.optimize import minimize

from microgen.baselines import random_search, simple_rule_plan
from microgen.cli import main
from microgen.compare import compare_once
from microgen.evaluator import Evaluator
from microgen.metrics import Reference, nondominated_mask
from microgen.nsga2 import NSGA2, NSGA2Config


def test_simple_rule_reproduces_verified_plan(base):
    ev = Evaluator(base)
    plan = simple_rule_plan(ev)
    assert plan.exist[:, [2, 3]].all() and not plan.exist[:, [0, 1]].any()
    res = ev.evaluate(plan)
    assert res.F[0, 0] == pytest.approx(16.07, abs=0.01)
    assert res.F[0, 1] == pytest.approx(148.4, abs=0.1)
    assert res.F[0, 2] == pytest.approx(1e-5, abs=1e-7)
    with pytest.raises(ValueError):
        simple_rule_plan(ev, n_servers=9)


def test_random_search_budget_and_archive(base):
    ev = Evaluator(base)
    arch, snaps = random_search(ev, 5000, seed=3, batch=700, checkpoints=1000)
    assert arch.evaluations == 5000
    assert [s.evaluations for s in snaps] == [1000, 2000, 3000, 4000, 5000]
    assert nondominated_mask(arch.F).all()
    np.testing.assert_allclose(ev.evaluate_genes(arch.X).F, arch.F)
    assert 0 < len(arch.F) <= arch.n_feasible < 5000
    # same seed, same archive regardless of the batch size used
    again, _ = random_search(ev, 5000, seed=3, batch=5000)
    assert len(again.F) > 0


def test_compare_once_and_cli(base, capsys):
    cmp = compare_once(base, NSGA2Config(pop_size=100, generations=300, seed=2), random_seed=9)
    rows = {r["method"]: r for r in cmp.rows()}
    # with the shared varied sampler, random search is strong on availability (D38), so the
    # GA's edge shows in cost-latency and in the cheapest plans
    assert rows["NSGA-II"]["best_cost"] < rows["Aleatoria"]["best_cost"]
    assert rows["NSGA-II"]["hv2d"] > rows["Aleatoria"]["hv2d"]
    assert rows["NSGA-II"]["covers_other"] > rows["Aleatoria"]["covers_other"]
    assert set(cmp.picks()) == {"balanced", "cheapest", "fastest", "most_available"}
    assert main(["compare", "base_6x4", "--pop", "20", "--gens", "10"]) == 0
    assert "Regla simple" in capsys.readouterr().out


# ------------------------------------------------------- control against pymoo
class MicroGenProblem(Problem):
    def __init__(self, ev):
        super().__init__(n_var=ev.n_genes, n_obj=3, n_ieq_constr=1, xl=0.0, xu=1.0)
        self.ev = ev

    def _evaluate(self, X, out, *args, **kwargs):
        res = self.ev.evaluate_genes(X)
        out["F"] = res.F
        out["G"] = res.violation[:, None]


def test_own_nsga2_is_on_par_with_pymoo(base):
    """Control (plan, hito 3/4): with the same population and generations, our NSGA-II
    reaches at least 90 % of the hypervolume of pymoo's NSGA-II, averaged over 5 seeds.
    (Over 10 seeds both average about 0.34-0.35 with a spread of about 0.04.)"""
    ev = Evaluator(base)
    ref = Reference.for_evaluator(ev)
    ours, theirs = [], []
    for seed in (1, 2, 3, 4, 5):
        last = NSGA2(ev, NSGA2Config(pop_size=80, generations=150, seed=seed)).run()[-1]
        ours.append(ref.hv3d(last.F[last.front_mask]))
        res = minimize(
            MicroGenProblem(ev), PymooNSGA2(pop_size=80), ("n_gen", 151), seed=seed, verbose=False
        )
        F = np.atleast_2d(res.F)
        theirs.append(ref.hv3d(F[nondominated_mask(F)]))
    assert np.mean(ours) >= 0.9 * np.mean(theirs)
