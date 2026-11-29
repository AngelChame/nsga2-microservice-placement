# MicroGen

**Sistema inteligente basado en algoritmos genéticos para el despliegue óptimo de microservicios en servidores.**

MicroGen usa el algoritmo genético multiobjetivo **NSGA-II** para proponer planes de despliegue: para cada par (servicio, servidor) decide si hay réplica, cuánta CPU recibe y qué parte del tráfico atiende. Cada plan se evalúa con tres objetivos que chocan entre sí:

- **Costo** del despliegue.
- **Latencia** promedio de extremo a extremo (cola M/M/1 por réplica más latencia de red).
- **Indisponibilidad** del sistema (enumerando los estados de falla de los servidores).

El resultado no es un único plan, sino un **frente de Pareto** con los mejores compromisos posibles.

> Todos los parámetros son valores de simulación, no mediciones de una infraestructura real. Cada escenario declara la procedencia de cada valor.

## Requisitos

- [uv](https://docs.astral.sh/uv/) (instala Python 3.12 si hace falta).
- `make` (opcional: cada objetivo es un solo comando que puede copiarse).

## Uso rápido

```bash
make setup                     # uv sync --frozen
make test                      # uv run pytest
uv run microgen scenarios      # lista los escenarios
uv run microgen show base_6x4  # muestra el escenario base
```

## Estructura

```
src/microgen/   código (escenarios, evaluador, NSGA-II, métricas, servidor)
escenarios/     escenarios en YAML, con la procedencia de cada valor
tests/          pruebas automáticas
docs/           documentación técnica
```

## Estado

En desarrollo. Ver [docs/arquitectura.md](docs/arquitectura.md).

## Licencia

MIT. Ver [LICENSE](LICENSE).

---

## Summary (English)

MicroGen places microservices on servers with a hand-written NSGA-II. Each individual is a full deployment plan (replica presence, CPU and traffic share per service-server pair) evaluated on three conflicting objectives: cost, end-to-end latency (M/M/1 queues plus network latency) and unavailability (exact enumeration of server failure states). All parameters are simulation values. Run `make setup && make test` to reproduce.
