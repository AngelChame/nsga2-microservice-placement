"""Command line entry point: ``microgen <command>``."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from microgen import __version__
from microgen.scenario import available_scenarios, load_scenario


def _cmd_scenarios(args: argparse.Namespace) -> int:
    for name in available_scenarios():
        sc = load_scenario(name)
        print(f"{name:<20} {sc.S} servicios x {sc.M} servidores ({sc.n_genes} genes)")
    return 0


def _cmd_show(args: argparse.Namespace) -> int:
    sc = load_scenario(args.scenario)
    print(f"{sc.name}: {sc.description}")
    print("\nServicios (k req/s por CPU, v visitas):")
    for svc in sc.services:
        print(f"  {svc.name:<16} k={svc.k:<6g} v={svc.v:g}")
    print("\nServidores (precio por CPU, disponibilidad, capacidad):")
    for srv in sc.servers:
        print(
            f"  {srv.name:<6} precio={srv.price:<5g} disp={srv.availability:<7g}"
            f" cap={srv.capacity:g}"
        )
    print(
        f"\nTráfico {sc.traffic:g} req/s, costo fijo {sc.fixed_cost:g},"
        f" red {sc.network_latency_ms:g} ms, utilización máx. {sc.max_utilization:g},"
        f" CPU [{sc.cpu_min:g}, {sc.cpu_max:g}]"
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="microgen", description=__doc__)
    parser.add_argument("--version", action="version", version=f"microgen {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("scenarios", help="lista los escenarios disponibles")
    p.set_defaults(func=_cmd_scenarios)

    p = sub.add_parser("show", help="muestra los parámetros de un escenario")
    p.add_argument("scenario", help="nombre en escenarios/ o ruta a un YAML")
    p.set_defaults(func=_cmd_show)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
