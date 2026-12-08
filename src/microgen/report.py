"""Outputs required by the registered form, as PNG figures and a Markdown report.

``microgen report`` runs the reference run (scenario, seed and configuration fixed below),
the random search with the same evaluations and the simple rule, draws every figure and
writes ``reporte.md``. When multi-seed experiment results exist in
``results/experiments``, their tables and the convergence plot are added.
"""

from __future__ import annotations

import csv
import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from microgen.baselines import random_search, simple_rule_plan  # noqa: E402
from microgen.evaluator import Evaluator, FloatArray, Plan  # noqa: E402
from microgen.metrics import AptitudConfig, Reference, coverage, extremes, knee_point  # noqa: E402
from microgen.nsga2 import NSGA2, Generation, NSGA2Config  # noqa: E402
from microgen.scenario import Scenario, load_scenario  # noqa: E402

ACCENT, SLATE, GREY, LIGHT = "#f5a524", "#2b3542", "#9aa5b1", "#d5dbe2"
PICK_NAMES = {
    "cheapest": "Más barato",
    "fastest": "Más rápido",
    "most_available": "Más disponible",
    "balanced": "Equilibrado",
    "aptitud": "Mejor aptitud",
}
plt.rcParams.update(
    {
        "font.size": 10,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.titleweight": "bold",
        "figure.dpi": 110,
        "savefig.bbox": "tight",
    }
)


def nines(u: FloatArray | float) -> FloatArray:
    return np.asarray(-np.log10(np.maximum(u, 1e-12)))


def fmt_av(u: float) -> str:
    return f"{(1 - u) * 100:.4f} %"


@dataclass
class ReferenceRun:
    scenario: Scenario
    config: NSGA2Config
    evaluator: Evaluator
    history: list[dict[str, Any]]
    last: Generation
    front_X: FloatArray
    front_F: FloatArray
    random_F: FloatArray
    rule_plan: Plan
    rule_F: FloatArray
    seconds: float
    random_seconds: float
    reference: Reference


def reference_run(
    scenario: Scenario, config: NSGA2Config, apt: AptitudConfig | None = None
) -> ReferenceRun:
    ev = Evaluator(scenario)
    ref = Reference.for_evaluator(ev, apt)
    history = []
    t0 = time.perf_counter()
    last = None
    for gen in NSGA2(ev, config).iterate():
        last = gen
        F = gen.F[gen.feasible]
        A = ref.aptitud(gen.F, gen.violation)
        if len(F):
            T = np.c_[F[:, :2], nines(F[:, 2])]
            top = int(np.argmax(A))  # best individual of the generation by product fitness
            history.append(
                {
                    "gen": gen.index,
                    "best": [T[:, 0].min(), T[:, 1].min(), T[:, 2].max()],
                    "mean": T.mean(axis=0).tolist(),
                    "aptitud_best": float(A[top]),
                    "aptitud_mean": float(A[gen.feasible].mean()),
                    "top_F": gen.F[top].tolist(),
                    "top_replicas": int(ev.decode(gen.X[top]).exist.sum()),
                    "n_feasible": int(gen.feasible.sum()),
                }
            )
        else:
            history.append({"gen": gen.index, "best": [np.nan] * 3, "mean": [np.nan] * 3,
                            "aptitud_best": np.nan, "aptitud_mean": np.nan, "top_F": None,
                            "top_replicas": 0, "n_feasible": 0})  # fmt: skip
    assert last is not None
    seconds = time.perf_counter() - t0
    X, F = last.archive_X, last.archive_F
    t0 = time.perf_counter()
    rnd, _ = random_search(ev, last.evaluations, 10_000 + config.seed, sampling=config.sampling)
    random_seconds = time.perf_counter() - t0
    rule = simple_rule_plan(ev)
    return ReferenceRun(
        scenario, config, ev, history, last, X, F, rnd.F, rule, ev.evaluate(rule).F,
        seconds, random_seconds, ref,
    )  # fmt: skip


# ----------------------------------------------------------------- figures
def fig_evolution(run: ReferenceRun, path: Path) -> None:
    g = [h["gen"] for h in run.history]
    titles = ["Costo", "Latencia (ms)", "Disponibilidad (nueves)"]
    notes = ["menos es mejor", "menos es mejor", "más es mejor"]
    fig, axes = plt.subplots(1, 4, figsize=(17, 3.6))
    for k, ax in enumerate(axes[:3]):
        ax.plot(g, [h["mean"][k] for h in run.history], color=GREY, lw=1.5, label="Promedio")
        ax.plot(g, [h["best"][k] for h in run.history], color=SLATE, lw=2.2, label="Mejor")
        ax.set_title(f"{titles[k]} · {notes[k]}", loc="left", fontsize=10)
        ax.set_xlabel("generación")
        ax.grid(alpha=0.25)
        if k == 1:
            ax.set_yscale("log")
    ax = axes[3]
    ax.plot(g, [h["aptitud_mean"] for h in run.history], color=GREY, lw=1.5, label="Promedio")
    ax.plot(g, [h["aptitud_best"] for h in run.history], color=ACCENT, lw=2.4, label="Mejor")
    ax.plot(g, np.fmax.accumulate([h["aptitud_best"] for h in run.history]), color=SLATE,
            lw=1.2, ls="--", label="Mejor histórico")  # fmt: skip
    ax.legend(frameon=False, fontsize=8)
    ax.set_title("Aptitud (producto) · más es mejor", loc="left", fontsize=10)
    ax.set_xlabel("generación")
    ax.grid(alpha=0.25)
    axes[0].legend(frameon=False)
    fig.suptitle(
        "Evolución de la aptitud por generación (planes válidos)", x=0.01, y=1.04, ha="left"
    )
    fig.savefig(path)
    plt.close(fig)


def _latency(F: FloatArray) -> FloatArray:
    return np.asarray(F[:, 1])


def _nines_of(F: FloatArray) -> FloatArray:
    return nines(F[:, 2])


def _staircase(x: FloatArray, y: FloatArray, maximize: bool) -> tuple[FloatArray, FloatArray]:
    """Points non-dominated in the plane (min x; min y, or max y), sorted by x."""
    order = np.lexsort((-y if maximize else y, x))
    xs, ys, best = [], [], -np.inf if maximize else np.inf
    for i in order:
        if (y[i] > best) if maximize else (y[i] < best):
            xs.append(x[i])
            ys.append(y[i])
            best = y[i]
    return np.array(xs), np.array(ys)


def fig_fronts(run: ReferenceRun, path: Path) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.6))
    picks = picks_of(run.front_F)
    for ax, (ylabel, yf) in zip(
        axes,
        (
            ("Latencia (ms)", _latency),
            ("Disponibilidad (nueves)", _nines_of),
        ),
        strict=True,
    ):
        ax.scatter(run.random_F[:, 0], yf(run.random_F), s=18, facecolors="none",
                   edgecolors=GREY, label="Búsqueda aleatoria (frente)")  # fmt: skip
        ax.scatter(run.front_F[:, 0], yf(run.front_F), s=22, color=ACCENT, label="Frente NSGA-II")
        for F, color, style in ((run.random_F, GREY, "--"), (run.front_F, ACCENT, "-")):
            sx, sy = _staircase(F[:, 0], yf(F), maximize=yf is _nines_of)
            ax.step(sx, sy, where="post", color=color, lw=1.6, ls=style, alpha=0.9)
        ax.scatter(run.rule_F[:, 0], yf(run.rule_F), s=70, marker="D", color=SLATE,
                   label="Regla simple")  # fmt: skip
        for key, i in picks.items():
            x, y = run.front_F[i, 0], yf(run.front_F[i : i + 1])[0]
            ax.annotate(PICK_NAMES[key], (x, y), xytext=(6, 6), textcoords="offset points",
                        fontsize=8.5, color=SLATE)  # fmt: skip
        ax.set_xlabel("Costo")
        ax.set_ylabel(ylabel)
        ax.grid(alpha=0.25)
    axes[0].set_title("Costo contra latencia", loc="left")
    axes[1].set_title("Costo contra disponibilidad", loc="left")
    axes[1].legend(frameon=False, loc="lower right")
    fig.savefig(path)
    plt.close(fig)


def fig_heatmaps(run: ReferenceRun, path: Path) -> None:
    ev, sc = run.evaluator, run.scenario
    picks = picks_of(run.front_F, run.reference)
    fig, axes = plt.subplots(1, len(picks), figsize=(4.2 * len(picks), 3.8), sharey=True)
    for ax, (key, i) in zip(np.atleast_1d(axes), picks.items(), strict=True):
        p = ev.decode(run.front_X[i])
        cpu = np.where(p.exist, p.cpu, 0.0)
        ax.imshow(cpu, cmap="Oranges", vmin=0, vmax=sc.cpu_max, aspect="auto")
        for s in range(ev.S):
            for j in range(ev.M):
                if p.exist[s, j]:
                    ax.text(j, s, f"{cpu[s, j]:.1f}", ha="center", va="center", fontsize=8,
                            color="white" if cpu[s, j] > 2.4 else SLATE)  # fmt: skip
        used = cpu.sum(axis=0)
        ax.set_xticks(range(ev.M), [f"{s.name}\n{u:.1f}/{s.capacity:g}" for s, u in
                                    zip(sc.servers, used, strict=True)], fontsize=8)  # fmt: skip
        ax.set_yticks(range(ev.S), [s.name for s in sc.services], fontsize=8)
        ax.set_title(PICK_NAMES[key], loc="left", fontsize=10)
    fig.suptitle("CPU por servicio y servidor (debajo: CPU usada / capacidad)", x=0.01, ha="left")
    fig.savefig(path)
    plt.close(fig)


def fig_convergence(experiments: dict[str, Any], path: Path) -> bool:
    series = []
    for name in ("base", "grande"):
        exp = experiments.get(name)
        if not exp:
            continue
        g = exp["groups"][0]
        c = g["summary"]["hv3d_curve"]
        x = np.arange(len(c["mean"])) * c["every"]
        series.append((g["scenario"], x, np.array(c["mean"]), np.array(c["std"]), exp["seeds"]))
    if not series:
        return False
    fig, ax = plt.subplots(figsize=(8, 3.8))
    for (label, x, m, s, n), color in zip(series, (ACCENT, SLATE), strict=False):
        ax.plot(x, m, color=color, lw=2, label=f"{label} ({n} semillas)")
        ax.fill_between(x, m - s, m + s, color=color, alpha=0.18)
    ax.set_xlabel("generación")
    ax.set_ylabel("hipervolumen 3D normalizado")
    ax.set_title("Convergencia: media ± desviación estándar", loc="left")
    ax.grid(alpha=0.25)
    ax.legend(frameon=False)
    fig.savefig(path)
    plt.close(fig)
    return True


# ------------------------------------------------------------------ tables
def picks_of(F: FloatArray, ref: Reference | None = None) -> dict[str, int]:
    p = extremes(F)
    p["balanced"] = knee_point(F)
    if ref is not None:
        p["aptitud"] = int(np.argmax(ref.aptitud(F)))
    return p


def best_per_generation(run: ReferenceRun, path: Path, rows_in_report: int = 16) -> str:
    """Best individual (highest product fitness) of every generation: full CSV + short table.

    NSGA-II does not maximize this number, so the best of one generation can drop a little;
    "Mejor histórico" is the best seen up to that generation (it never drops).
    """
    head = ["Generación", "Aptitud mejor", "Mejor histórico", "Aptitud promedio", "Costo",
            "Latencia (ms)", "Nueves", "Réplicas", "Válidos"]  # fmt: skip
    rows = []
    so_far = -np.inf
    for h in run.history:
        f = h["top_F"]
        if f is None:
            rows.append([str(h["gen"]), "–", "–", "–", "–", "–", "–", "0", "0"])
            continue
        so_far = max(so_far, h["aptitud_best"])
        rows.append([str(h["gen"]), f"{h['aptitud_best']:.4f}", f"{so_far:.4f}",
                     f"{h['aptitud_mean']:.4f}", f"{f[0]:.2f}", f"{f[1]:.1f}",
                     f"{float(nines(f[2])):.2f}", str(h["top_replicas"]),
                     str(h["n_feasible"])])  # fmt: skip
    with path.open("w", encoding="utf-8", newline="") as fh:
        csv.writer(fh).writerows([head, *rows])
    step = max(1, len(rows) // rows_in_report)
    shown = sorted({*range(0, len(rows), step), len(rows) - 1})
    return md_table(head, [rows[i] for i in shown])


def md_table(head: list[str], rows: list[list[str]]) -> str:
    align = ["---"] + ["---:"] * (len(head) - 1)
    lines = ["| " + " | ".join(head) + " |", "| " + " | ".join(align) + " |"]
    lines += ["| " + " | ".join(r) + " |" for r in rows]
    return "\n".join(lines)


def plan_table(run: ReferenceRun, x: FloatArray) -> str:
    ev, sc = run.evaluator, run.scenario
    p = ev.decode(x)
    frac = ev.traffic_fractions(p.exist, p.weight)
    rows = []
    for s in range(ev.S):
        cells = [
            f"{p.cpu[s, j]:.2f} CPU · {frac[s, j] * 100:.0f} %" if p.exist[s, j] else "·"
            for j in range(ev.M)
        ]
        rows.append([sc.services[s].name, *cells])
    return md_table(["Servicio", *[s.name for s in sc.servers]], rows)


def mean_std(d: dict[str, float], digits: int = 4) -> str:
    return f"{d['mean']:.{digits}f} ± {d['std']:.{digits}f}"


def experiment_section(experiments: dict[str, Any]) -> str:
    out: list[str] = []
    rows = []
    for name in ("base", "grande", "red_4ms", "operadores", "poblacion", "robustez"):
        exp = experiments.get(name)
        if not exp:
            continue
        for g in exp["groups"]:
            s = g["summary"]
            w = s["wilcoxon"].get("hv3d")
            rnd = s["random"]["hv3d"]
            rows.append(
                [
                    f"{name}: {g['scenario']} · {g['label']}",
                    str(exp["seeds"]),
                    mean_std(s["ga"]["hv3d"]),
                    mean_std(rnd) if rnd["runs_with_value"] else "sin planes válidos",
                    f"{g['rule']['hv3d']:.4f}",
                    f"{w['p_value']:.1e} ({w['ga_wins']}/{w['n']})" if w else "–",
                ]
            )
    if rows:
        out.append("### Hipervolumen 3D con varias semillas\n")
        out.append(
            "Mismas evaluaciones para el NSGA-II y la búsqueda aleatoria (semillas pareadas)."
            " La última columna es la prueba de Wilcoxon de rangos con signo, unilateral"
            " (H₁: el NSGA-II es mayor), y cuántas corridas gana el NSGA-II.\n"
        )
        out.append(
            md_table(
                ["Experimento", "Semillas", "NSGA-II", "Aleatoria", "Regla simple", "p (gana)"],
                rows,
            )
        )
        rows2 = []
        for name in ("base", "grande", "red_4ms"):
            exp = experiments.get(name)
            if not exp:
                continue
            s = exp["groups"][0]["summary"]
            for method, label in (("ga", "NSGA-II"), ("random", "Aleatoria")):
                m = s[method]
                if not m["best_cost"]["runs_with_value"]:
                    rows2.append([f"{name} · {label}", "–", "–", "–", "0"])
                    continue
                rows2.append(
                    [
                        f"{name} · {label}",
                        mean_std(m["best_cost"], 2),
                        mean_std(m["best_latency_ms"], 1),
                        mean_std(m["best_nines"], 2),
                        f"{m['front']['mean']:.0f}",
                    ]
                )
        out.append("\n### Mejores valores alcanzados (media ± desviación)\n")
        out.append(
            md_table(
                [
                    "Experimento · método",
                    "Costo",
                    "Latencia (ms)",
                    "Disponibilidad (nueves)",
                    "Tamaño del frente",
                ],
                rows2,
            )  # fmt: skip
        )
    val = experiments.get("validacion")
    if val:
        v = val["groups"][0]["validation"]
        s = v["summary"]
        out.append("\n### Validación contra el frente exacto\n")
        out.append(
            f"En el escenario reducido discretizado hay {v['plans_in_grid']:,} planes"
            f" ({v['feasible_plans']:,} válidos) y el frente exacto tiene"
            f" {v['exact_front_size']} planes (fuerza bruta en {v['brute_force_seconds']:.1f} s)."
            f" El NSGA-II, sobre la misma malla y con {v['evaluations_per_run']:,} evaluaciones"
            f" por corrida ({v['evaluations_per_run'] / v['plans_in_grid'] * 100:.0f} % del"
            f" espacio), en {val['seeds']} semillas:\n"
        )
        out.append(
            md_table(
                ["Medida", "Media ± desviación"],
                [
                    ["Planes del frente exacto encontrados", mean_std(s["match_rate"], 3)],
                    [
                        "Frente exacto cubierto (débilmente dominado)",
                        mean_std(s["exact_covered"], 3),
                    ],
                    ["Hipervolumen 3D respecto al exacto", mean_std(s["hv3d_ratio"], 4)],
                ],
            )
        )
    return "\n".join(out)


def load_experiments(directory: Path) -> dict[str, Any]:
    out = {}
    if directory.exists():
        for p in sorted(directory.glob("*.json")):
            out[p.stem] = json.loads(p.read_text(encoding="utf-8"))
    return out


def _aptitud_text(ref: Reference, p: dict[str, Any]) -> str:
    """Formula paragraph of the report; with the default scales it reads as it always did."""
    if ref.apt == AptitudConfig():
        return (
            "`Aptitud = nueves × 1/(1 + costo/costo_ref) × 1/(1 + latencia/latencia_ref)`,"
            f" con costo_ref = {ref.nadir[0]:.1f} (costo máximo posible del escenario),"
            f" latencia_ref = {ref.nadir[1]:.0f} ms y un piso de"
            f" {-ref.ideal[2]:.2f} nueves (la mejor disponibilidad posible). Un plan que rompe"
            " una restricción vale 0. Es una métrica de reporte: el NSGA-II no la usa para"
            " seleccionar.\n"
        )
    disp = "nueves" if p["availability"] == "nueves" else "porcentaje de disponibilidad"
    return (
        f"`Aptitud = {disp} × 1/(1 + costo/{p['cost_ref']:g}) × 1/(1 + latencia/"
        f"{p['latency_ref']:g})`, con las escalas elegidas en la línea de comandos"
        f" (`--apt-costo`, `--apt-latencia`, `--apt-disponibilidad`; por defecto costo_ref ="
        f" {ref.nadir[0]:.1f}, latencia_ref = {ref.nadir[1]:.0f} ms y nueves). Un plan que"
        " rompe una restricción vale 0. Es una métrica de reporte: el NSGA-II no la usa para"
        " seleccionar, así que el frente es el mismo con cualquier escala.\n"
    )


def build_report(
    out_dir: str | Path = "docs/resultados",
    scenario: str = "base_6x4",
    config: NSGA2Config | None = None,
    experiments_dir: str | Path = "results/experiments",
    apt: AptitudConfig | None = None,
) -> Path:
    config = config or NSGA2Config(pop_size=100, generations=300, seed=1)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    sc = load_scenario(scenario)
    run = reference_run(sc, config, apt)
    fig_evolution(run, out / "evolucion.png")
    fig_fronts(run, out / "frentes.png")
    fig_heatmaps(run, out / "mapas_cpu.png")
    experiments = load_experiments(Path(experiments_dir))
    has_conv = fig_convergence(experiments, out / "convergencia.png")

    ref = run.reference
    apt_p = ref.aptitud_params()
    picks = picks_of(run.front_F, ref)
    front_apt = ref.aptitud(run.front_F)
    best_table = best_per_generation(run, out / "mejor_por_generacion.csv")
    cmp_rows = []
    for key, i in picks.items():
        f = run.front_F[i]
        p = run.evaluator.decode(run.front_X[i])
        cmp_rows.append([PICK_NAMES[key], f"{f[0]:.2f}", f"{f[1]:.1f}", fmt_av(f[2]),
                         str(int(p.exist.sum())), f"{front_apt[i]:.4f}"])  # fmt: skip
    rf = run.rule_F[0]
    rule_apt = float(ref.aptitud(run.rule_F)[0])
    cmp_rows.append(["Regla simple", f"{rf[0]:.2f}", f"{rf[1]:.1f}", fmt_av(rf[2]),
                     str(int(run.rule_plan.exist.sum())), f"{rule_apt:.4f}"])  # fmt: skip

    def method_row(name: str, F: FloatArray) -> list[str]:
        if len(F) == 0:
            return [name, "0", "–", "–", "–", "–", "–"]
        best = np.min(F, axis=0)
        return [
            name,
            str(len(F)),
            f"{ref.hv2d(F):.4f}",
            f"{ref.hv3d(F):.4f}",
            f"{best[0]:.2f}",
            f"{best[1]:.1f}",
            fmt_av(float(best[2])),
        ]

    base_rows = [
        method_row("NSGA-II", run.front_F),
        method_row("Búsqueda aleatoria", run.random_F),
        method_row("Regla simple", run.rule_F),
    ]
    detail = "\n\n".join(
        f"**{PICK_NAMES[k]}**\n\n{plan_table(run, run.front_X[i])}" for k, i in picks.items()
    )
    sections = [
        "# Resultados de MicroGen\n",
        "> Generado con `microgen report` (o `make reproduce`). Todos los números son de"
        " simulación. No editar a mano.\n",
        f"Corrida de referencia: escenario `{sc.name}` ({sc.S} servicios × {sc.M} servidores,"
        f" {sc.n_genes} genes), población {config.pop_size}, {config.generations} generaciones,"
        f" semilla {config.seed}.\n",
        "## Resumen de ejecución\n",
        md_table(
            ["Medida", "Valor"],
            [
                ["Evaluaciones", f"{run.last.evaluations:,}"],
                ["Generaciones", str(config.generations)],
                ["Tiempo del NSGA-II", f"{run.seconds:.2f} s"],
                [
                    "Tiempo de la búsqueda aleatoria (mismas evaluaciones)",
                    f"{run.random_seconds:.2f} s",
                ],
                ["Planes en el frente final", str(len(run.front_F))],
            ],
        ),  # fmt: skip
        "\n## Evolución de la aptitud\n",
        "![Evolución](evolucion.png)\n",
        "La cuarta gráfica es la aptitud en forma de producto que pide el curso:\n",
        _aptitud_text(ref, apt_p),
        "### Mejor individuo por generación\n",
        "El de mayor aptitud en cada generación (muestra; todas las generaciones están en"
        " `mejor_por_generacion.csv`).\n",
        best_table,
        "",
        "## Frentes de Pareto\n",
        "![Frentes](frentes.png)\n",
        "Los puntos son todos los planes no dominados en los tres objetivos; la línea une los"
        " que nadie supera en ese plano. Ambos métodos usan las mismas evaluaciones y el mismo"
        " muestreo inicial.\n",
        "## Planes destacados\n",
        "Más barato, más rápido y más disponible son los extremos del frente; Equilibrado es"
        " el knee point (D19); Mejor aptitud es el plan del frente con la aptitud producto más"
        " alta.\n",
        md_table(
            ["Plan", "Costo", "Latencia (ms)", "Disponibilidad", "Réplicas", "Aptitud"], cmp_rows
        ),  # fmt: skip
        "\n![Mapas de calor de CPU](mapas_cpu.png)\n",
        "### Despliegue de cada plan (CPU y porcentaje del tráfico del servicio)\n",
        detail,
        "\n## Comparación con las líneas base (misma corrida)\n",
        md_table(
            [
                "Método",
                "Frente",
                "HV 2D",
                "HV 3D",
                "Mejor costo",
                "Mejor latencia",
                "Mejor disponibilidad",
            ],
            base_rows,
        ),  # fmt: skip
        f"\nEl frente del NSGA-II cubre el {coverage(run.front_F, run.random_F) * 100:.0f} % del"
        " frente aleatorio, y el aleatorio cubre el"
        f" {coverage(run.random_F, run.front_F) * 100:.0f} % del NSGA-II.\n",
    ]
    exp_md = experiment_section(experiments)
    if exp_md:
        sections += ["## Experimentos con varias semillas\n", exp_md]
        if has_conv:
            sections.append("\n![Convergencia](convergencia.png)\n")
    else:
        sections.append(
            "\n_Sin resultados de experimentos: corre `make experiments` para agregarlos._\n"
        )
    path = out / "reporte.md"
    path.write_text("\n".join(sections) + "\n", encoding="utf-8", newline="\n")
    return path
