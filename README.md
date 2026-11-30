# MicroGen

**Sistema inteligente basado en algoritmos genéticos para el despliegue óptimo de microservicios en servidores.**

MicroGen usa un **NSGA-II escrito desde cero** para proponer planes de despliegue: para cada par (servicio, servidor) decide si hay réplica, cuánta CPU recibe y qué parte del tráfico atiende. Cada plan se califica con tres objetivos que chocan entre sí:

- **Costo** del despliegue (CPU por precio del servidor, más un costo fijo por réplica).
- **Latencia** promedio de extremo a extremo (una cola M/M/1 por réplica más la latencia de red entre servidores).
- **Disponibilidad** (probabilidad exacta, enumerando los estados de falla de los servidores).

El resultado no es un único plan sino una **aproximación del frente de Pareto**: los mejores compromisos que encontró entre los tres objetivos (un algoritmo genético no garantiza el óptimo exacto; por eso se valida contra el frente exacto de un escenario reducido). Una interfaz web muestra el clúster en 3D y el frente en 2D, movidos por la misma línea de tiempo, con un recorrido guiado para explicar el algoritmo.

> Todos los parámetros son valores de simulación, no mediciones de una infraestructura real. Cada escenario declara la procedencia de cada valor.

## Inicio rápido

Requisitos: [uv](https://docs.astral.sh/uv/) (instala Python 3.12 si hace falta), Node 20+ con [pnpm](https://pnpm.io/) y, opcionalmente, `make`.

```bash
make setup      # dependencias con versiones fijas (uv.lock y pnpm-lock.yaml)
make check      # lint, tipos y pruebas de Python
make run        # corridas de demostración + interfaz + servidor en http://127.0.0.1:8000
```

Sin `make`, cada objetivo del `Makefile` es un solo comando que se puede copiar.

`make doctor` comprueba que `uv` y `pnpm` estén disponibles. Si `uv` se instaló con `pip` y su carpeta no está en el PATH de la terminal, el `Makefile` usa `python -m uv` automáticamente; también se puede indicar a mano: `make UV="python -m uv" setup`. En Windows, después de instalar una herramienta hay que abrir una terminal nueva para que tome el PATH actualizado.

Comandos de la línea de comandos:

```bash
uv run microgen scenarios                  # escenarios disponibles
uv run microgen run base_6x4 --seed 1      # una corrida, guardada en results/runs/
uv run microgen compare base_6x4           # NSGA-II contra búsqueda aleatoria y regla simple
uv run microgen experiment experiments/base.yaml   # 30 semillas con prueba de Wilcoxon
uv run microgen report                     # figuras y tablas en docs/resultados/
make reproduce                             # todos los experimentos y el reporte, desde cero
```

## Resultados

El reporte completo, con las figuras que pide el formulario (evolución, frentes de Pareto, los planes destacados con su mapa de calor de CPU y las comparaciones), está en [docs/resultados/reporte.md](docs/resultados/reporte.md) y se regenera con `make reproduce`. Los hallazgos principales, la lista de salidas del formulario y las limitaciones están en [docs/entrega.md](docs/entrega.md).

## Cómo está hecho

| Parte | Dónde | Documentación |
|---|---|---|
| Modelo (costo, latencia, disponibilidad, restricciones) | `src/microgen/evaluator.py` | [docs/modelo.md](docs/modelo.md) |
| NSGA-II, líneas base y métricas | `src/microgen/nsga2.py`, `baselines.py`, `metrics.py` | [docs/algoritmo.md](docs/algoritmo.md) |
| Escenarios y experimentos | `escenarios/`, `experiments/`, `src/microgen/experiment.py` | [docs/arquitectura.md](docs/arquitectura.md) |
| Servidor (API y WebSocket) | `src/microgen/server.py` | [docs/arquitectura.md](docs/arquitectura.md) |
| Interfaz (Svelte, D3, Three.js) | `app/` | [docs/arquitectura.md](docs/arquitectura.md) |

El evaluador en Python es la única fuente de verdad: la interfaz no recalcula nada, solo dibuja lo que el servidor le envía. Cada corrida queda determinada por el escenario, la configuración y la semilla, y se reproduce bit por bit.

## Licencia

MIT. Ver [LICENSE](LICENSE).

---

## Summary (English)

MicroGen places microservices on servers with a hand-written NSGA-II (bounded SBX, polynomial mutation, constrained dominance, an external non-dominated archive and a varied-density initial population). Each individual is a full deployment plan (replica presence, CPU and traffic share per service-server pair) evaluated on three conflicting objectives: cost, end-to-end latency (M/M/1 queues plus network latency) and unavailability (exact enumeration of server failure states). The algorithm is validated against an exact brute-force front on a reduced instance and against pymoo's NSGA-II, and compared with random search and a simple rule over 30 paired seeds with Wilcoxon tests. A Svelte + D3 + Three.js interface replays or streams runs from a FastAPI server, with a guided tour. All parameters are simulation values. Run `make setup && make run` to try it, or `make reproduce` to regenerate every result.
