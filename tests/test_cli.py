from microgen.cli import main


def test_cli_lists_scenarios(capsys):
    assert main(["scenarios"]) == 0
    assert "base_6x4" in capsys.readouterr().out


def test_cli_show(capsys):
    assert main(["show", "base_6x4"]) == 0
    out = capsys.readouterr().out
    assert "Frontend" in out and "S4" in out
