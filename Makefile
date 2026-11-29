# MicroGen: common tasks. Requires uv (https://docs.astral.sh/uv/).
# Recipes are single commands so they run the same under sh and cmd.exe.

.PHONY: help setup test lint typecheck check experiments report reproduce

help:
	@echo "make setup        instala las dependencias con versiones fijas (uv.lock)"
	@echo "make test         corre las pruebas"
	@echo "make lint         revisa el estilo (ruff)"
	@echo "make typecheck    revisa los tipos (mypy)"
	@echo "make check        lint + typecheck + test"
	@echo "make experiments  corre todos los experimentos de experiments/ (varios minutos)"
	@echo "make report       genera docs/resultados/ (figuras y reporte.md)"
	@echo "make reproduce    experiments + report: regenera todos los resultados"

setup:
	uv sync --frozen

test:
	uv run --frozen pytest

lint:
	uv run --frozen ruff check src tests
	uv run --frozen ruff format --check src tests

typecheck:
	uv run --frozen mypy

check: lint typecheck test

experiments:
	uv run --frozen microgen experiment experiments/base.yaml experiments/muestreo.yaml experiments/red_4ms.yaml experiments/operadores.yaml experiments/poblacion.yaml experiments/validacion.yaml experiments/grande.yaml experiments/robustez.yaml experiments/convergencia.yaml

report:
	uv run --frozen microgen report

reproduce: experiments report