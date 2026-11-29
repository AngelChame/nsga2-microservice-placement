import pytest

from microgen.scenario import Scenario, from_dict, load_scenario


def make_scenario(
    k, v, price, avail, cap, *, traffic=80.0, fixed=0.5, net=25.0, ucap=0.95, name="test"
) -> Scenario:
    return from_dict(
        {
            "name": name,
            "services": [
                {"name": f"s{i}", "k": ki, "v": vi}
                for i, (ki, vi) in enumerate(zip(k, v, strict=True))
            ],
            "servers": [
                {"name": f"S{j + 1}", "price": p, "availability": a, "capacity": c}
                for j, (p, a, c) in enumerate(zip(price, avail, cap, strict=True))
            ],
            "params": {
                "traffic": traffic,
                "fixed_cost": fixed,
                "network_latency_ms": net,
                "max_utilization": ucap,
                "cpu_min": 0.5,
                "cpu_max": 4.0,
            },
        },
        require_provenance=False,
    )


@pytest.fixture(scope="session")
def base() -> Scenario:
    return load_scenario("base_6x4")


@pytest.fixture(scope="session")
def toy() -> Scenario:
    """Toy scenario of MODEL.md: 3 services, 2 servers, net = 4 ms."""
    return make_scenario(
        k=[120, 90, 60], v=[1, 0.8, 0.2], price=[1.0, 1.3], avail=[0.95, 0.99], cap=[8, 8], net=4.0
    )
