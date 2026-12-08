import json

import pytest

from microgen.cli import main


def test_cli_lists_scenarios(capsys):
    assert main(["scenarios"]) == 0
    assert "base_6x4" in capsys.readouterr().out


def test_cli_aptitud_options(tmp_path, capsys):
    out = tmp_path / "r.json"
    args = [
        "run",
        "base_6x4",
        "--pop",
        "8",
        "--gens",
        "2",
        "--quiet",
        "--out",
        str(out),
        "--apt-costo",
        "7.5",
        "--apt-latencia",
        "100",
        "--apt-disponibilidad",
        "porcentaje",
    ]
    assert main(args) == 0
    meta = json.loads(out.read_text(encoding="utf-8"))["meta"]["aptitud"]
    assert meta["cost_ref"] == 7.5 and meta["latency_ref"] == 100.0
    assert meta["availability"] == "porcentaje"
    for bad in (["--apt-costo", "0"], ["--apt-disponibilidad", "fraccion"]):
        with pytest.raises(SystemExit):
            main(["run", "base_6x4", *bad])
    capsys.readouterr()


def test_cli_show(capsys):
    assert main(["show", "base_6x4"]) == 0
    out = capsys.readouterr().out
    assert "Frontend" in out and "S4" in out
