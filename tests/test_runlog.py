import json

import numpy as np
import pytest

from microgen.cli import main
from microgen.evaluator import Evaluator
from microgen.metrics import AptitudConfig, Reference
from microgen.nsga2 import NSGA2, NSGA2Config
from microgen.runlog import RunRecorder, load_run, save_run
from microgen.scenario import from_dict

CFG = NSGA2Config(pop_size=20, generations=10, seed=7)


def record(base):
    rec = RunRecorder(base, CFG.to_dict())
    gens = list(rec.record(NSGA2(Evaluator(base), CFG).iterate()))
    return rec.document(), gens


def test_aptitud_scales_are_stored_and_used(base):
    doc, _ = record(base)
    assert doc["meta"]["aptitud"]["availability"] == "nueves"
    assert doc["meta"]["aptitud"]["cost_ref"] == pytest.approx(54.4)
    apt = AptitudConfig(cost_ref=10.0, latency_ref=100.0, availability="porcentaje")
    rec = RunRecorder(base, CFG.to_dict(), aptitud=apt)
    gens = list(rec.record(NSGA2(Evaluator(base), CFG).iterate()))
    doc2 = rec.document()
    assert doc2["meta"]["aptitud"]["cost_ref"] == 10.0
    assert doc2["meta"]["aptitud"]["availability"] == "porcentaje"
    # el NSGA-II no cambia: mismos objetivos generación por generación
    assert [g["F"] for g in doc2["generations"]] == [g["F"] for g in doc["generations"]]
    ref = Reference.for_evaluator(Evaluator(base), apt)
    a = ref.aptitud(gens[-1].F, gens[-1].violation)
    assert doc2["generations"][-1]["stats"]["aptitud_best"] == pytest.approx(a.max(), rel=1e-6)


def test_document_structure(base):
    doc, gens = record(base)
    assert doc["format"] == "microgen-run" and doc["version"] == 1
    assert doc["meta"]["evaluations"] == 20 * 11
    assert doc["meta"]["config"]["seed"] == 7
    assert len(doc["generations"]) == 11
    g = doc["generations"][-1]
    assert len(g["F"]) == len(g["rank"]) == len(g["violation"]) == 20
    assert g["stats"]["front_size"] == int(gens[-1].front_mask.sum())


def test_stats_carry_product_fitness(base):
    doc, gens = record(base)
    ref = Reference.for_evaluator(Evaluator(base))
    for rec, gen in zip(doc["generations"], gens, strict=True):
        st = rec["stats"]
        if not gen.feasible.any():
            assert st["aptitud_best"] is None
            continue
        a = ref.aptitud(gen.F, gen.violation)
        assert st["aptitud_best"] == pytest.approx(a.max(), rel=1e-6)
        assert st["aptitud_mean"] <= st["aptitud_best"]
        i = st["picks"]["aptitud"]
        assert a[i] == a.max() and gen.feasible[i]


def test_save_load_round_trip(tmp_path, base):
    doc, _ = record(base)
    path = save_run(doc, tmp_path / "runs" / "r.json")
    assert load_run(path) == json.loads(path.read_text(encoding="utf-8"))


def test_final_genes_and_stored_inputs_reproduce_the_run(tmp_path, base):
    doc, gens = record(base)
    doc = load_run(save_run(doc, tmp_path / "r.json"))
    # the stored genes evaluate to the stored objectives
    X = np.array(doc["final"]["X"])
    np.testing.assert_array_equal(X, gens[-1].X)
    np.testing.assert_allclose(
        Evaluator(base).evaluate_genes(X).F, doc["generations"][-1]["F"], rtol=1e-6
    )
    # the stored scenario and configuration rebuild every generation exactly
    sc = from_dict(doc["meta"]["scenario"])
    again = NSGA2(Evaluator(sc), NSGA2Config(**doc["meta"]["config"])).run()
    for a, b in zip(again, gens, strict=True):
        np.testing.assert_array_equal(a.X, b.X)


def test_cli_run(tmp_path, capsys):
    out = tmp_path / "run.json"
    assert main(["run", "base_6x4", "--pop", "12", "--gens", "4", "--out", str(out)]) == 0
    assert "evaluaciones" in capsys.readouterr().out
    assert load_run(out)["meta"]["generations"] == 4
