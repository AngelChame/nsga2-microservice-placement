# MicroGen: common tasks. Requires uv (https://docs.astral.sh/uv/).
# Recipes are single commands so they run the same under sh and cmd.exe.

.PHONY: help setup test lint typecheck check

help:
	@echo "make setup      instala las dependencias con versiones fijas (uv.lock)"
	@echo "make test       corre las pruebas"
	@echo "make lint       revisa el estilo (ruff)"
	@echo "make typecheck  revisa los tipos (mypy)"
	@echo "make check      lint + typecheck + test"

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
