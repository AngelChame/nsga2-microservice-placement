# Arquitectura

MicroGen tiene una sola fuente de verdad para el modelo y el algoritmo: el paquete de Python `microgen`. La interfaz solo dibuja lo que el servidor le envía y no recalcula nada.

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
| `generator.py` | Escenarios grandes con semilla fija (`microgen generate`). | Hecho |
| `bruteforce.py` | Frente exacto del escenario reducido sobre una malla, y evaluador que lleva al NSGA-II a la misma malla. | Hecho |
| `experiment.py` | Experimentos de varias semillas (`experiments/*.yaml`): media ± desviación, Wilcoxon pareado, curvas de convergencia, sensibilidad y validación. | Hecho |
| `report.py` | Gráficas y tablas del formulario en `docs/resultados/` (`microgen report`). | Hecho |
| `server.py` | FastAPI + WebSocket: escenarios, corridas guardadas, detalle de planes (reconstruye generaciones anteriores), línea base aleatoria y modo en vivo (`microgen serve`). | Hecho |
| `app/` | Interfaz Svelte + D3 + Three.js (borrador 2): modo guiado de 6 pasos y modo Explorar; no recalcula el modelo. | Hecho |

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

## Escenarios disponibles

| Escenario | Tamaño | Uso |
|---|---|---|
| `base_6x4` | 6 × 4, 72 genes | escenario registrado en el formulario |
| `grande_12x8` | 12 × 8, 288 genes | demostración de escala (semilla 2026) |
| `robustez/grande_12x8_r1..r5` | 12 × 8 | robustez: otras semillas |
| `reducido_3x2` | 3 × 2, 18 genes | validación contra el frente exacto |

## Experimentos

Cada archivo de `experiments/` define escenarios, semillas y configuraciones. `microgen experiment experiments/base.yaml` guarda el resultado en `results/experiments/`. La semilla `s` del NSGA-II se empareja con la semilla `10000 + s` de la búsqueda aleatoria, de modo que la prueba de Wilcoxon compara corrida contra corrida.

## Servidor e interfaz

`make run` genera las corridas de demostración (`results/runs/`), compila la interfaz (`app/dist`) y levanta `microgen serve` en http://127.0.0.1:8000. En desarrollo, `cd app && pnpm dev` sirve la interfaz con recarga y la conecta al servidor por proxy.

| Ruta | Para qué |
|---|---|
| `GET /api/scenarios`, `/api/scenarios/{nombre}` | escenarios, con el plan de la regla simple |
| `GET /api/runs`, `/api/runs/{id}` | corridas guardadas (modo repetición) |
| `GET /api/runs/{id}/plan?gen=G&index=I` | detalle de un plan; las generaciones anteriores se reconstruyen con la semilla |
| `GET /api/runs/{id}/baseline` | búsqueda aleatoria con el mismo presupuesto y muestreo |
| `WS /ws/live` | corrida en vivo: `start`, `pause`, `resume`, `step`, `speed`, `plan`, `stop` |

El servidor solo acepta nombres de escenario y de corrida que existen en disco (nunca rutas que mande el cliente) y escucha en 127.0.0.1 por defecto.
