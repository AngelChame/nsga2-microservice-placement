"""Command line entry point: ``microgen <command>``."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from microgen import __version__
from microgen.compare import compare_once
from microgen.evaluator import Evaluator
from microgen.experiment import ExperimentSpec, run_experiment, save_results
from microgen.generator import generate, write_scenario
from microgen.metrics import AVAILABILITY_MODES, AptitudConfig
from microgen.nsga2 import MUTATIONS, NSGA2, NSGA2Config
from microgen.runlog import RunRecorder, generation_stats, save_run
from microgen.sampling import SAMPLERS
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
        mutation=args.mutation,
        mutation_prob=args.pm,
        mutation_eta=args.eta_m,
        mutation_sigma=args.sigma,
        sampling=args.sampling,
        seed=args.seed,
    )
    recorder = RunRecorder(sc, config.to_dict(), aptitud=_aptitud_config(args))
    for gen in recorder.record(NSGA2(Evaluator(sc), config).iterate()):
        if not args.quiet and (gen.index % max(1, config.generations // 10) == 0):
            st = generation_stats(gen, recorder.reference)
            best = st["best"]
            print(
                f"gen {gen.index:>4}  factibles {st['n_feasible']:>4}  frente {st['front_size']:>4}"
                f"  mejor costo {best[0]}  latencia {best[1]} ms  indisp. {best[2]}"
                f"  aptitud {st['aptitud_best']}"
            )
    out = Path(args.out) if args.out else Path("results/runs") / f"{sc.name}_s{config.seed}.json"
    doc = recorder.document()
    save_run(doc, out)
    print(
        f"{doc['meta']['evaluations']} evaluaciones, {doc['meta']['generations']} generaciones,"
        f" {doc['meta']['elapsed_s']} s -> {out}"
    )
    return 0


def _fmt_unav(u: float) -> str:
    return f"{(1 - u) * 100:.4f} % ({u:.2e})"


def _cmd_compare(args: argparse.Namespace) -> int:
    sc = load_scenario(args.scenario)
    config = NSGA2Config(pop_size=args.pop, generations=args.gens, seed=args.seed)
    cmp = compare_once(sc, config, random_seed=args.seed + 1000)
    print(
        f"{sc.name}: {cmp.evaluations} evaluaciones por método · NSGA-II {cmp.ga_seconds:.2f} s"
        f" · aleatoria {cmp.random_seconds:.2f} s"
    )
    head = f"{'Método':<13}{'Frente':>7}{'HV 2D':>8}{'HV 3D':>8}{'Costo':>9}{'Lat. ms':>9}"
    print(head + "  Mejor disponibilidad")
    for r in cmp.rows():
        print(
            f"{r['method']:<13}{r['front_size']:>7}{r['hv2d']:>8.4f}{r['hv3d']:>8.4f}"
            f"{r['best_cost']:>9.2f}{r['best_latency_ms']:>9.1f}  "
            f"{_fmt_unav(r['best_unavailability'])}"
        )
    rows = cmp.rows()
    print(
        f"\nEl frente del NSGA-II cubre el {rows[0]['covers_other'] * 100:.0f} % del frente"
        f" aleatorio; el aleatorio cubre el {rows[1]['covers_other'] * 100:.0f} % del NSGA-II."
    )
    print("\nPlanes destacados del frente del NSGA-II:")
    names = {
        "balanced": "Equilibrado",
        "cheapest": "Más barato",
        "fastest": "Más rápido",
        "most_available": "Más disponible",
    }
    for key, idx in cmp.picks().items():
        f = cmp.ga_front[idx]
        print(
            f"  {names[key]:<15} costo {f[0]:6.2f} · latencia {f[1]:7.1f} ms ·"
            f" disponibilidad {_fmt_unav(f[2])}"
        )
    return 0


def _cmd_generate(args: argparse.Namespace) -> int:
    data = generate(args.name, args.services, args.servers, args.seed, traffic=args.traffic)
    out = Path(args.out) if args.out else Path("escenarios") / f"{args.name}.yaml"
    write_scenario(data, out)
    print(f"{args.name}: {args.services} servicios x {args.servers} servidores -> {out}")
    return 0


def _print_experiment(result: dict[str, Any]) -> None:
    for g in result["groups"]:
        print(f"\n{g['scenario']} · {g['label']}")
        if "validation" in g:
            v = g["validation"]
            s = v["summary"]
            print(
                f"  frente exacto: {v['exact_front_size']} planes de {v['plans_in_grid']}"
                f" ({v['brute_force_seconds']:.1f} s); NSGA-II con {v['evaluations_per_run']}"
                f" evaluaciones encuentra el {s['match_rate']['mean'] * 100:.1f} %"
                f" ± {s['match_rate']['std'] * 100:.1f} y logra"
                f" {s['hv3d_ratio']['mean'] * 100:.2f} % del hipervolumen exacto"
            )
            continue
        s = g["summary"]
        for m in ("hv2d", "hv3d", "best_cost", "best_latency_ms", "best_nines", "front"):
            ga, rnd = s["ga"][m], s["random"][m]
            print(
                f"  {m:<16} NSGA-II {ga['mean']:9.4f} ± {ga['std']:.4f}"
                f"   aleatoria {rnd['mean']:9.4f} ± {rnd['std']:.4f}"
            )
        for m, w in s["wilcoxon"].items():
            print(
                f"  Wilcoxon {m}: p = {w['p_value']:.2e} (NSGA-II gana {w['ga_wins']} de {w['n']})"
            )


def _cmd_experiment(args: argparse.Namespace) -> int:
    for path in args.files:
        spec = ExperimentSpec.load(path)
        print(f"== {spec.name} ({spec.kind}) ==")
        result = run_experiment(spec, seeds=args.seeds)
        out = save_results(result, args.out_dir)
        _print_experiment(result)
        print(f"-> {out}")
    return 0


def _cmd_report(args: argparse.Namespace) -> int:
    from microgen.report import build_report  # matplotlib loads only when needed

    config = NSGA2Config(pop_size=args.pop, generations=args.gens, seed=args.seed)
    path = build_report(
        args.out_dir, args.scenario, config, args.experiments_dir, _aptitud_config(args)
    )
    print(f"reporte -> {path}")
    return 0


def _cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    from microgen.server import create_app

    app = create_app(args.runs_dir, args.static_dir)
    print(f"MicroGen en http://{args.host}:{args.port}")
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
    return 0


def _aptitud_config(args: argparse.Namespace) -> AptitudConfig:
    return AptitudConfig(args.apt_costo, args.apt_latencia, args.apt_disponibilidad)


def _positive(text: str) -> float:
    value = float(text)
    if not value > 0:
        raise argparse.ArgumentTypeError("debe ser mayor que 0")
    return value


def _add_aptitud_args(p: argparse.ArgumentParser) -> None:
    """Scales of the product fitness. They change only the reported aptitud, never NSGA-II."""
    d = AptitudConfig()
    g = p.add_argument_group("aptitud producto (solo cambia el reporte, no el NSGA-II)")
    g.add_argument(
        "--apt-costo",
        type=_positive,
        default=d.cost_ref,
        help="costo de referencia (por defecto: el plan más caro del escenario)",
    )
    g.add_argument(
        "--apt-latencia",
        type=_positive,
        default=d.latency_ref,
        help="latencia de referencia en ms (por defecto 1000)",
    )
    g.add_argument(
        "--apt-disponibilidad",
        choices=AVAILABILITY_MODES,
        default=d.availability,
        help="la disponibilidad entra como nueves o como porcentaje",
    )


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
    p.add_argument("--mutation", choices=MUTATIONS, default=d.mutation, help="tipo de mutación")
    p.add_argument(
        "--pm", type=float, default=d.mutation_prob, help="prob. de mutación por gen (1/n)"
    )
    p.add_argument("--eta-m", type=float, default=d.mutation_eta, help="índice de la polinomial")
    p.add_argument("--sigma", type=float, default=d.mutation_sigma, help="desv. de la gaussiana")
    p.add_argument("--sampling", choices=SAMPLERS, default=d.sampling, help="población inicial")
    p.add_argument("--out", help="archivo de salida (por defecto results/runs/...)")
    p.add_argument("--quiet", action="store_true", help="no imprime el progreso")
    _add_aptitud_args(p)
    p.set_defaults(func=_cmd_run)

    p = sub.add_parser("compare", help="NSGA-II contra búsqueda aleatoria y regla simple")
    p.add_argument("scenario", help="nombre en escenarios/ o ruta a un YAML")
    p.add_argument("--seed", type=int, default=d.seed)
    p.add_argument("--pop", type=int, default=d.pop_size, help="tamaño de población")
    p.add_argument("--gens", type=int, default=d.generations, help="generaciones")
    p.set_defaults(func=_cmd_compare)

    p = sub.add_parser("generate", help="genera un escenario grande con semilla fija")
    p.add_argument("name")
    p.add_argument("--services", type=int, default=12)
    p.add_argument("--servers", type=int, default=8)
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--traffic", type=float, default=80.0)
    p.add_argument("--out", help="ruta del YAML (por defecto escenarios/<name>.yaml)")
    p.set_defaults(func=_cmd_generate)

    p = sub.add_parser("experiment", help="corre experimentos de varias semillas")
    p.add_argument("files", nargs="+", help="archivos experiments/*.yaml")
    p.add_argument("--seeds", type=int, help="sobrescribe el número de semillas (pruebas rápidas)")
    p.add_argument("--out-dir", default="results/experiments")
    p.set_defaults(func=_cmd_experiment)

    p = sub.add_parser("report", help="genera las gráficas y tablas del formulario")
    p.add_argument("--scenario", default="base_6x4")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--pop", type=int, default=100)
    p.add_argument("--gens", type=int, default=300)
    p.add_argument("--out-dir", default="docs/resultados")
    p.add_argument("--experiments-dir", default="results/experiments")
    _add_aptitud_args(p)
    p.set_defaults(func=_cmd_report)

    p = sub.add_parser("serve", help="servidor de la interfaz (API y WebSocket)")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--runs-dir", default="results/runs")
    p.add_argument("--static-dir", default="app/dist", help="interfaz compilada, si existe")
    p.set_defaults(func=_cmd_serve)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
