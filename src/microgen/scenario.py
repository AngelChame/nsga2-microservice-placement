"""Scenario definition and YAML loading.

A scenario holds every fixed input of the problem: the services, the servers and the
global parameters. Every value must declare its provenance ("supuesto" for an assumed
simulation value, "dato" for a value backed by a source), so that reports never present
simulated numbers as measurements.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

#: Maximum number of servers: availability enumerates 2**M server states.
MAX_SERVERS = 16

#: Keys whose provenance every scenario must declare.
PROVENANCE_KEYS = (
    "services.k",
    "services.v",
    "servers.price",
    "servers.availability",
    "servers.capacity",
    "traffic",
    "fixed_cost",
    "network_latency_ms",
    "max_utilization",
    "cpu_range",
)
PROVENANCE_KINDS = ("supuesto", "dato")

SCENARIOS_DIR = Path(__file__).resolve().parents[2] / "escenarios"


class ScenarioError(ValueError):
    """Raised when a scenario file is missing fields or holds invalid values."""


@dataclass(frozen=True)
class Service:
    name: str
    k: float  # service rate per CPU unit (req/s)
    v: float  # visit ratio (calls per external request)


@dataclass(frozen=True)
class Server:
    name: str
    price: float  # cost per CPU unit
    availability: float  # probability that the server is up
    capacity: float  # CPU units available


@dataclass(frozen=True)
class Provenance:
    kind: str  # "supuesto" or "dato"
    note: str = ""


@dataclass(frozen=True)
class Scenario:
    name: str
    description: str
    services: tuple[Service, ...]
    servers: tuple[Server, ...]
    traffic: float  # total external requests per second
    fixed_cost: float  # fixed cost per replica
    network_latency_ms: float  # latency added by a call between different servers
    max_utilization: float  # maximum utilization per replica (rho < max_utilization)
    cpu_min: float
    cpu_max: float
    provenance: dict[str, Provenance] = field(default_factory=dict)

    @property
    def S(self) -> int:  # noqa: N802 - mathematical notation used across the project
        return len(self.services)

    @property
    def M(self) -> int:  # noqa: N802
        return len(self.servers)

    @property
    def n_genes(self) -> int:
        """Three genes (presence, CPU, traffic weight) per service-server pair."""
        return 3 * self.S * self.M

    def to_dict(self) -> dict[str, Any]:
        """Plain-data form, used to store the exact scenario next to each run."""
        return {
            "name": self.name,
            "description": self.description,
            "services": [{"name": s.name, "k": s.k, "v": s.v} for s in self.services],
            "servers": [
                {
                    "name": s.name,
                    "price": s.price,
                    "availability": s.availability,
                    "capacity": s.capacity,
                }
                for s in self.servers
            ],
            "params": {
                "traffic": self.traffic,
                "fixed_cost": self.fixed_cost,
                "network_latency_ms": self.network_latency_ms,
                "max_utilization": self.max_utilization,
                "cpu_min": self.cpu_min,
                "cpu_max": self.cpu_max,
            },
            "provenance": {k: {"kind": p.kind, "note": p.note} for k, p in self.provenance.items()},
        }


def _num(data: dict[str, Any], key: str, where: str) -> float:
    if key not in data:
        raise ScenarioError(f"{where}: falta el campo '{key}'")
    value = data[key]
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ScenarioError(f"{where}: '{key}' debe ser numérico, no {value!r}")
    return float(value)


def from_dict(data: dict[str, Any], *, require_provenance: bool = True) -> Scenario:
    """Build and validate a scenario from plain data (the parsed YAML)."""
    if not isinstance(data, dict):
        raise ScenarioError("el escenario debe ser un mapa YAML")
    name = str(data.get("name", "")).strip()
    if not name:
        raise ScenarioError("falta el nombre del escenario ('name')")

    raw_services = data.get("services")
    raw_servers = data.get("servers")
    if not isinstance(raw_services, list) or not raw_services:
        raise ScenarioError("'services' debe ser una lista no vacía")
    if not isinstance(raw_servers, list) or not raw_servers:
        raise ScenarioError("'servers' debe ser una lista no vacía")

    services = []
    for idx, s in enumerate(raw_services):
        where = f"services[{idx}]"
        if not isinstance(s, dict):
            raise ScenarioError(f"{where}: debe ser un mapa")
        svc = Service(
            name=str(s.get("name", f"svc{idx}")), k=_num(s, "k", where), v=_num(s, "v", where)
        )
        if svc.k <= 0:
            raise ScenarioError(f"{where}: k debe ser > 0")
        if svc.v < 0:
            raise ScenarioError(f"{where}: v debe ser >= 0")
        services.append(svc)

    servers = []
    for idx, s in enumerate(raw_servers):
        where = f"servers[{idx}]"
        if not isinstance(s, dict):
            raise ScenarioError(f"{where}: debe ser un mapa")
        srv = Server(
            name=str(s.get("name", f"S{idx + 1}")),
            price=_num(s, "price", where),
            availability=_num(s, "availability", where),
            capacity=_num(s, "capacity", where),
        )
        if srv.price <= 0:
            raise ScenarioError(f"{where}: price debe ser > 0")
        if not 0.0 < srv.availability <= 1.0:
            raise ScenarioError(f"{where}: availability debe estar en (0, 1]")
        if srv.capacity <= 0:
            raise ScenarioError(f"{where}: capacity debe ser > 0")
        servers.append(srv)

    if len(servers) > MAX_SERVERS:
        raise ScenarioError(f"a lo sumo {MAX_SERVERS} servidores (se enumeran 2^M estados)")
    for label, items in (("servicios", services), ("servidores", servers)):
        names = [it.name for it in items]
        if len(set(names)) != len(names):
            raise ScenarioError(f"nombres de {label} repetidos: {names}")

    params = data.get("params")
    if not isinstance(params, dict):
        raise ScenarioError("falta el bloque 'params'")
    traffic = _num(params, "traffic", "params")
    fixed_cost = _num(params, "fixed_cost", "params")
    net = _num(params, "network_latency_ms", "params")
    ucap = _num(params, "max_utilization", "params")
    cpu_min = _num(params, "cpu_min", "params")
    cpu_max = _num(params, "cpu_max", "params")
    if traffic <= 0:
        raise ScenarioError("params.traffic debe ser > 0")
    if fixed_cost < 0 or net < 0:
        raise ScenarioError("params.fixed_cost y params.network_latency_ms deben ser >= 0")
    if not 0.0 < ucap <= 1.0:
        raise ScenarioError("params.max_utilization debe estar en (0, 1]")
    if not 0.0 < cpu_min < cpu_max:
        raise ScenarioError("se requiere 0 < cpu_min < cpu_max")

    provenance: dict[str, Provenance] = {}
    raw_prov = data.get("provenance") or {}
    if not isinstance(raw_prov, dict):
        raise ScenarioError("'provenance' debe ser un mapa")
    for key, value in raw_prov.items():
        if isinstance(value, str):
            value = {"kind": value}
        if not isinstance(value, dict) or value.get("kind") not in PROVENANCE_KINDS:
            raise ScenarioError(f"provenance.{key}: 'kind' debe ser uno de {PROVENANCE_KINDS}")
        provenance[str(key)] = Provenance(kind=value["kind"], note=str(value.get("note", "")))
    if require_provenance:
        missing = [k for k in PROVENANCE_KEYS if k not in provenance]
        if missing:
            raise ScenarioError(f"falta declarar la procedencia de: {', '.join(missing)}")

    return Scenario(
        name=name,
        description=str(data.get("description", "")).strip(),
        services=tuple(services),
        servers=tuple(servers),
        traffic=traffic,
        fixed_cost=fixed_cost,
        network_latency_ms=net,
        max_utilization=ucap,
        cpu_min=cpu_min,
        cpu_max=cpu_max,
        provenance=provenance,
    )


def resolve_path(name_or_path: str | Path) -> Path:
    """Accept a file path or the bare name of a scenario in ``escenarios/``."""
    p = Path(name_or_path)
    if p.is_file():
        return p
    stem = p.stem if p.suffix in (".yaml", ".yml") else p.name
    for base in (Path.cwd() / "escenarios", SCENARIOS_DIR):
        for suffix in (".yaml", ".yml"):
            candidate = base / f"{stem}{suffix}"
            if candidate.is_file():
                return candidate
    raise FileNotFoundError(f"no se encontró el escenario '{name_or_path}'")


def load_scenario(name_or_path: str | Path) -> Scenario:
    path = resolve_path(name_or_path)
    with path.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    try:
        return from_dict(data)
    except ScenarioError as exc:
        raise ScenarioError(f"{path.name}: {exc}") from exc


def available_scenarios() -> list[str]:
    """Names of the scenarios shipped in ``escenarios/``."""
    if not SCENARIOS_DIR.exists():
        return []
    return sorted(p.stem for p in SCENARIOS_DIR.glob("*.yaml"))
