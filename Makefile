# MicroGen: common tasks. Requires uv (https://docs.astral.sh/uv/) and, for the
# interface, Node 20+ with pnpm. Recipes are single commands so they run the same
# under sh (Linux, macOS) and cmd.exe (Windows).

# Find uv: the `uv` command, or `python -m uv` when uv was installed with pip and its
# Scripts folder is not on this terminal's PATH. Override with `make UV="..." <target>`.
ifeq ($(OS),Windows_NT)
  PYTHON ?= python
  EXE := .exe
  HOME_DIR := $(subst \,/,$(USERPROFILE))
  UV_ON_PATH := $(shell where uv 2>NUL)
  PNPM_ON_PATH := $(shell where pnpm 2>NUL)
else
  PYTHON ?= python3
  EXE :=
  HOME_DIR := $(HOME)
  UV_ON_PATH := $(shell command -v uv 2>/dev/null)
  PNPM_ON_PATH := $(shell command -v pnpm 2>/dev/null)
endif
ifneq ($(strip $(UV_ON_PATH)),)
  UV ?= uv
else ifneq ($(wildcard $(HOME_DIR)/.local/bin/uv$(EXE)),)
  UV ?= $(HOME_DIR)/.local/bin/uv$(EXE)
else ifneq ($(findstring uv ,$(shell $(PYTHON) -m uv --version 2>&1)),)
  UV ?= $(PYTHON) -m uv
endif

.PHONY: help doctor need-uv need-pnpm setup test lint typecheck check experiments report reproduce demo app app-check run

help:
	@echo "make doctor       comprueba que uv y pnpm estén disponibles"
	@echo "make setup        instala las dependencias con versiones fijas (uv.lock, pnpm-lock.yaml)"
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

need-uv:
ifeq ($(strip $(UV)),)
	$(error uv no encontrado. Corre 'make doctor' o instala uv: https://docs.astral.sh/uv/ (o usa: make UV="ruta/uv.exe" setup))
endif

need-pnpm:
ifeq ($(strip $(PNPM_ON_PATH)),)
	$(error pnpm no encontrado. Instala con: npm install -g pnpm (y abre una terminal nueva))
endif

doctor:
	@echo uv en el PATH: [$(strip $(UV_ON_PATH))]
	@echo uv que se usara: [$(strip $(UV))]
	@echo python: [$(PYTHON)]
	@echo pnpm en el PATH: [$(strip $(PNPM_ON_PATH))]
	@echo Si alguno sale vacio, abre una terminal nueva o revisa la instalacion (README).

setup: need-uv need-pnpm
	$(UV) sync --frozen
	cd app && pnpm install --frozen-lockfile

test: need-uv
	$(UV) run --frozen pytest

lint: need-uv
	$(UV) run --frozen ruff check src tests
	$(UV) run --frozen ruff format --check src tests

typecheck: need-uv
	$(UV) run --frozen mypy

check: lint typecheck test

experiments: need-uv
	$(UV) run --frozen microgen experiment experiments/base.yaml experiments/muestreo.yaml experiments/red_4ms.yaml experiments/operadores.yaml experiments/poblacion.yaml experiments/validacion.yaml experiments/grande.yaml experiments/robustez.yaml experiments/convergencia.yaml

report: need-uv
	$(UV) run --frozen microgen report

reproduce: experiments report

demo: need-uv
	$(UV) run --frozen microgen run base_6x4 --seed 1 --quiet
	$(UV) run --frozen microgen run grande_12x8 --seed 1 --quiet

app: need-pnpm
	cd app && pnpm install --frozen-lockfile && pnpm build

app-check: need-pnpm
	cd app && pnpm check && pnpm vitest run

run: demo app
	$(UV) run --frozen microgen serve
