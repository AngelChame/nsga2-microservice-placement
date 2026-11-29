"""Command line entry point: ``microgen <command>``."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from microgen import __version__
from microgen.evaluator import Evaluator
from microgen.nsga2 import NSGA2, NSGA2Config
from microgen.runlog import RunRecorder, generation_stats, save_run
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


def _cmd_run(args: argparse.Namespace) -> int:
    sc = load_scenario(args.scenario)
    config = NSGA2Config(
        pop_size=args.pop,
        generations=args.gens,
        crossover_prob=args.pc,
        crossover_eta=args.eta,
        mutation_prob=args.pm,
        mutation_sigma=args.sigma,
        seed=args.seed,
    )
    recorder = RunRecorder(sc, config.to_dict())
    for gen in recorder.record(NSGA2(Evaluator(sc), config).iterate()):
        if not args.quiet and (gen.index % max(1, config.generations // 10) == 0):
            st = generation_stats(gen)
            best = st["best"]
            print(
                f"gen {gen.index:>4}  factibles {st['n_feasible']:>4}  frente {st['front_size']:>4}"
                f"  mejor costo {best[0]}  latencia {best[1]} ms  indisp. {best[2]}"
            )
    out = Path(args.out) if args.out else Path("results/runs") / f"{sc.name}_s{config.seed}.json"
    doc = recorder.document()
    save_run(doc, out)
    print(
        f"{doc['meta']['evaluations']} evaluaciones, {doc['meta']['generations']} generaciones,"
        f" {doc['meta']['elapsed_s']} s -> {out}"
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

    d = NSGA2Config()
    p = sub.add_parser("run", help="corre el NSGA-II y guarda cada generación en JSON")
    p.add_argument("scenario", help="nombre en escenarios/ o ruta a un YAML")
    p.add_argument("--seed", type=int, default=d.seed)
    p.add_argument("--pop", type=int, default=d.pop_size, help="tamaño de población")
    p.add_argument("--gens", type=int, default=d.generations, help="generaciones")
    p.add_argument("--pc", type=float, default=d.crossover_prob, help="prob. de cruza por pareja")
    p.add_argument("--eta", type=float, default=d.crossover_eta, help="índice de SBX")
    p.add_argument("--pm", type=float, default=d.mutation_prob, help="prob. de mutación por gen")
    p.add_argument("--sigma", type=float, default=d.mutation_sigma, help="desv. de la mutación")
    p.add_argument("--out", help="archivo de salida (por defecto results/runs/...)")
    p.add_argument("--quiet", action="store_true", help="no imprime el progreso")
    p.set_defaults(func=_cmd_run)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
