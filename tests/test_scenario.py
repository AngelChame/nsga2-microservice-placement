import copy

import pytest

from microgen.scenario import PROVENANCE_KEYS, ScenarioError, from_dict, load_scenario

BASE = load_scenario("base_6x4")


def test_base_scenario_matches_registered_form():
    sc = BASE
    assert (sc.S, sc.M, sc.n_genes) == (6, 4, 72)
    assert [s.k for s in sc.services] == [120, 100, 90, 80, 60, 100]
    assert [s.v for s in sc.services] == [1.0, 0.5, 0.8, 0.4, 0.2, 0.2]
    assert [s.price for s in sc.servers] == [1.0, 1.1, 1.4, 1.8]
    assert [s.availability for s in sc.servers] == [0.95, 0.97, 0.99, 0.999]
    assert all(s.capacity == 8 for s in sc.servers)
    assert (sc.traffic, sc.fixed_cost, sc.network_latency_ms) == (80, 0.5, 25)
    assert (sc.max_utilization, sc.cpu_min, sc.cpu_max) == (0.95, 0.5, 4.0)


def test_every_value_declares_provenance():
    assert set(PROVENANCE_KEYS) <= set(BASE.provenance)
    assert all(p.kind in ("supuesto", "dato") for p in BASE.provenance.values())


def test_round_trip_through_dict():
    assert from_dict(BASE.to_dict()) == BASE


def _broken(mutator):
    data = copy.deepcopy(BASE.to_dict())
    mutator(data)
    return data


@pytest.mark.parametrize(
    "mutator",
    [
        lambda d: d["services"][0].update(k=0),
        lambda d: d["services"][0].update(v=-1),
        lambda d: d["services"][0].pop("k"),
        lambda d: d["services"][0].update(k="rápido"),
        lambda d: d["servers"][0].update(availability=1.5),
        lambda d: d["servers"][0].update(price=0),
        lambda d: d["servers"][1].update(name="S1"),
        lambda d: d["params"].update(max_utilization=0),
        lambda d: d["params"].update(cpu_min=5),
        lambda d: d["params"].update(traffic=-3),
        lambda d: d.update(services=[]),
        lambda d: d["provenance"].pop("traffic"),
        lambda d: d["provenance"].update(traffic={"kind": "inventado"}),
    ],
)
def test_invalid_scenarios_are_rejected(mutator):
    with pytest.raises(ScenarioError):
        from_dict(_broken(mutator))


def test_missing_scenario_name():
    with pytest.raises(FileNotFoundError):
        load_scenario("no_existe")
