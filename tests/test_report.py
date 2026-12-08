from microgen.nsga2 import NSGA2Config
from microgen.report import build_report


def test_report_without_experiments(tmp_path):
    out = build_report(
        tmp_path / "rep",
        "base_6x4",
        NSGA2Config(pop_size=30, generations=15, seed=1),
        tmp_path / "no-experiments",
    )
    text = out.read_text(encoding="utf-8")
    for fig in ("evolucion.png", "frentes.png", "mapas_cpu.png"):
        assert (tmp_path / "rep" / fig).stat().st_size > 10_000
        assert fig in text
    for word in (
        "Resumen de ejecución",
        "Más barato",
        "Más rápido",
        "Más disponible",
        "Regla simple",
    ):
        assert word in text
    assert "make experiments" in text
    # aptitud producto: curva, mejor individuo por generación y columna en la tabla
    for word in ("Aptitud = nueves", "Mejor individuo por generación", "Mejor aptitud",
                 "| Aptitud |"):  # fmt: skip
        assert word in text
    rows = (tmp_path / "rep" / "mejor_por_generacion.csv").read_text(encoding="utf-8").splitlines()
    assert len(rows) == 1 + 16  # encabezado + generaciones 0..15
    assert rows[0].startswith("Generación,Aptitud mejor")  # says how to add the multi-seed tables
