# MicroGen: common tasks. Requires uv (https://docs.astral.sh/uv/).
# Recipes are single commands so they run the same under sh and cmd.exe.

.PHONY: help setup test lint typecheck check experiments report reproduce demo app app-check run

help:
	@echo "make setup        instala las dependencias con versiones fijas (uv.lock)"
	@echo "make test         corre las pruebas"
	@echo "make lint         revisa el estilo (ruff)"
	@echo "make typecheck    revisa los tipos (mypy)"
	@echo "make check        lint + typecheck + test"
	@echo "make experiments  corre todos los experimentos de experiments/ (varios minutos)"
	@echo "make report       genera docs/resultados/ (figuras y reporte.md)"
	@echo "make reproduce    experiments + report: regenera todos los resultados"
	@echo "make demo         genera las corridas de repetición de la interfaz"
	@echo "make app          instala y compila la interfaz (pnpm)"
	@echo "make run          demo + app + servidor en http://127.0.0.1:8000"

setup:
	uv sync --frozen
	cd app && pnpm install --frozen-lockfile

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
demo:
	uv run --frozen microgen run base_6x4 --seed 1 --quiet
	uv run --frozen microgen run grande_12x8 --seed 1 --quiet

app:
	cd app && pnpm install --frozen-lockfile && pnpm build

app-check:
	cd app && pnpm check && pnpm vitest run

run: demo app
	uv run --frozen microgen serve
