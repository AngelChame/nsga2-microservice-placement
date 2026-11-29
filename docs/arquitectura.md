# Arquitectura

MicroGen tiene una sola fuente de verdad para el modelo y el algoritmo: el paquete de Python `microgen`. La interfaz (cuando exista) solo dibuja lo que el servidor le envía y no recalcula nada.

## Módulos

| Módulo | Responsabilidad | Estado |
|---|---|---|
| `scenario.py` | Carga y valida escenarios YAML; exige la procedencia de cada valor. | Hecho |
| `cli.py` | Comando `microgen` (`scenarios`, `show`, `run`, `compare`). | Hecho |
| `evaluator.py` | Costo, latencia, indisponibilidad y violación de restricciones, vectorizado sobre la población ([modelo](modelo.md)). | Hecho |
| `nsga2.py` | NSGA-II propio con regla de Deb, SBX acotada y mutación polinomial; entrega una generación a la vez ([algoritmo](algoritmo.md)). | Hecho |
| `runlog.py` | Archivo JSON `microgen-run` con cada generación, para reproducir y repetir corridas. | Hecho |
| `baselines.py` | Búsqueda aleatoria y regla simple ([algoritmo](algoritmo.md)). | Hecho |
| `metrics.py` | Hipervolumen 2D y 3D normalizados, cobertura, knee point y extremos. | Hecho |
| `compare.py` | Una corrida de NSGA-II contra aleatoria y regla simple (`microgen compare`). | Hecho |
| `bruteforce.py` | Frente exacto del escenario reducido. | Pendiente |
| `stats.py` | 30 semillas, media ± desviación, Wilcoxon. | Pendiente |
| `report.py` | Gráficas y tablas del formulario. | Pendiente |
| `server.py` | FastAPI + WebSocket, modo en vivo y repetición. | Pendiente |

## Escenarios

Cada archivo de `escenarios/` declara:

- `services`: nombre, `k` (tasa de servicio por CPU, req/s) y `v` (razón de visitas).
- `servers`: nombre, `price` (costo por CPU), `availability` y `capacity` (CPU).
- `params`: `traffic`, `fixed_cost`, `network_latency_ms`, `max_utilization`, `cpu_min`, `cpu_max`.
- `provenance`: para cada grupo de valores, `kind: supuesto` o `kind: dato`, con una nota.

El primer servicio es el punto de entrada (frontend) y llama a todos los demás (grafo en estrella).

## Reproducibilidad

- Dependencias fijas en `uv.lock`; `make setup` instala exactamente esas versiones.
- GitHub Actions corre lint, tipos y pruebas en Linux y Windows en cada push.

## Corridas

`microgen run <escenario> --seed N` guarda en `results/runs/` un archivo `microgen-run` (formato descrito en `src/microgen/runlog.py`) con, por generación, los objetivos, la violación y el rango de cada individuo, más estadísticas (mejor y promedio, hipervolumen 2D y 3D, y los índices de los planes destacados). Solo la última población guarda sus genes; cualquier generación anterior se reconstruye bit por bit volviendo a correr con el escenario, la configuración y la semilla guardados (las pruebas lo verifican).
