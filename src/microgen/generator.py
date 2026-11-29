"""Generation of larger scenarios from a fixed seed (D16).

The first six services and the four server tiers are those of the base scenario, so a
generated scenario extends the registered one instead of replacing it. Every generated
value is marked as "supuesto" and the note records the seed that produced it.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import yaml

from microgen.scenario import PROVENANCE_KEYS, from_dict

BASE_SERVICES = [
    ("Frontend", 120, 1.0),
    ("Login", 100, 0.5),
    ("Catálogo", 90, 0.8),
    ("Carrito", 80, 0.4),
    ("Pagos", 60, 0.2),
    ("Notificaciones", 100, 0.2),
]
EXTRA_SERVICE_NAMES = [
    "Búsqueda",
    "Recomendaciones",
    "Inventario",
    "Envíos",
    "Reseñas",
    "Analítica",
    "Cupones",
    "Facturación",
    "Soporte",
    "Imágenes",
]
#: (price per CPU, availability) of the four tiers of the base scenario.
SERVER_TIERS = [(1.0, 0.95), (1.1, 0.97), (1.4, 0.99), (1.8, 0.999)]


def generate(
    name: str,
    n_services: int,
    n_servers: int,
    seed: int,
    *,
    traffic: float = 80.0,
    capacity: float = 8.0,
    network_latency_ms: float = 25.0,
) -> dict[str, Any]:
    """Plain-data scenario (validated) ready to be written as YAML."""
    if not 1 <= n_services <= len(BASE_SERVICES) + len(EXTRA_SERVICE_NAMES):
        raise ValueError("número de servicios fuera de rango")
    if n_servers < 1:
        raise ValueError("se necesita al menos un servidor")
    rng = np.random.default_rng(seed)
    services = [{"name": n, "k": k, "v": v} for n, k, v in BASE_SERVICES[: min(6, n_services)]]
    for idx in range(n_services - len(services)):
        services.append(
            {
                "name": EXTRA_SERVICE_NAMES[idx],
                "k": int(rng.integers(12, 25)) * 5,  # 60..120 req/s per CPU, step 5
                "v": round(float(rng.uniform(0.1, 0.6)), 2),
            }
        )
    servers = []
    for j in range(n_servers):
        price, avail = SERVER_TIERS[j % len(SERVER_TIERS)]
        servers.append(
            {
                "name": f"S{j + 1}",
                "price": round(price * float(rng.uniform(0.9, 1.1)), 2),
                "availability": avail,
                "capacity": capacity,
            }
        )
    note = f"Generado con `microgen generate` (semilla {seed}); valor de simulación."
    data = {
        "name": name,
        "description": (
            f"Escenario generado de {n_services} servicios y {n_servers} servidores (semilla"
            f" {seed}). Los 6 primeros servicios y los niveles de servidor son los del escenario"
            " base; el resto son supuestos."
        ),
        "services": services,
        "servers": servers,
        "params": {
            "traffic": traffic,
            "fixed_cost": 0.5,
            "network_latency_ms": network_latency_ms,
            "max_utilization": 0.95,
            "cpu_min": 0.5,
            "cpu_max": 4.0,
        },
        "provenance": {key: {"kind": "supuesto", "note": note} for key in PROVENANCE_KEYS},
    }
    from_dict(data)  # validate
    return data


def write_scenario(data: dict[str, Any], path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    header = "# Generado automáticamente: no editar a mano. Regenerar con `microgen generate`.\n"
    text = yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=100)
    path.write_text(header + text, encoding="utf-8", newline="\n")
    return path
