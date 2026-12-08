# Entrega: salidas, hallazgos y limitaciones

Todos los números de esta página salen de `make reproduce` (30 semillas por configuración, salvo donde se indica) y son de simulación. El detalle está en [resultados/reporte.md](resultados/reporte.md).

## Salidas que pide el formulario

| Salida registrada | Dónde está |
|---|---|
| Gráficas de evolución de la aptitud (mejor y promedio por generación) | `docs/resultados/evolucion.png`; en la interfaz, pestaña Convergencia |
| Aptitud en forma de producto, `nueves × 1/(1 + costo/costo_ref) × 1/(1 + latencia/latencia_ref)` | `src/microgen/metrics.py` (`aptitud`); curva en `evolucion.png` (cuarta gráfica); fórmula en [modelo.md](modelo.md) |
| Tabla del mejor individuo por generación | reporte, "Mejor individuo por generación"; todas las generaciones en `docs/resultados/mejor_por_generacion.csv` |
| Valor de aptitud en la tabla de soluciones | reporte, columna "Aptitud" de "Planes destacados"; en la interfaz, tarjeta Aptitud y botón "Mejor aptitud" |
| Escalas de la aptitud ajustables (costo y latencia de referencia, nueves o porcentaje) | `microgen run/report --apt-costo --apt-latencia --apt-disponibilidad`; en la interfaz, "Ajustar la aptitud" |
| Frente de Pareto: costo contra latencia y costo contra disponibilidad | `docs/resultados/frentes.png`; en la interfaz, panel Frente de Pareto con los dos ejes |
| Tres mejores individuos (más barato, más rápido, más disponible) | tabla "Planes destacados" del reporte, más el plan Equilibrado (knee point) |
| Por individuo: tabla servicio × servidor con CPU y % de tráfico | reporte, "Despliegue de cada plan"; en la interfaz, pestaña Despliegue |
| Mapa de calor del uso de CPU por servidor | `docs/resultados/mapas_cpu.png`; en la interfaz, el clúster 3D |
| Tabla comparativa de costo, latencia y disponibilidad | reporte, "Planes destacados" |
| Comparación contra soluciones aleatorias y una regla simple, con las mismas evaluaciones | reporte, "Comparación con las líneas base" y "Experimentos con varias semillas"; en la interfaz, pestaña Comparación |
| Resumen de ejecución (evaluaciones, generaciones, tiempo) | reporte, "Resumen de ejecución" |

## Qué resultado da el algoritmo

El NSGA-II no garantiza el óptimo exacto: entrega una **aproximación del frente de Pareto**, el conjunto de los mejores compromisos entre costo, latencia y disponibilidad que encontró con el presupuesto de evaluaciones dado. Por eso se valida contra un frente exacto donde se puede calcular, y se compara contra otras formas de buscar con el mismo presupuesto.

## Hallazgos

### Validación

- En el escenario reducido discretizado (175 616 planes, frente exacto por fuerza bruta), el NSGA-II encuentra en promedio el **87 %** de los planes del frente exacto y el **99.6 %** de su hipervolumen, evaluando el 11 % del espacio (30 semillas).
- Frente al NSGA-II de pymoo, con la misma población inicial uniforme, población y generaciones, alcanza el mismo hipervolumen (10 semillas, diferencia no significativa).

### Dos experimentos complementarios: cómo empieza la búsqueda

Los dos se presentan con el mismo peso porque responden preguntas distintas (D40). En ambos, el NSGA-II y la búsqueda aleatoria usan la misma población inicial y las mismas 30 100 evaluaciones; escenario 6×4, 30 semillas pareadas.

| | Población inicial uniforme | Población inicial variada |
|---|---|---|
| Qué pregunta responde | ¿Qué aporta la búsqueda genética por sí sola? | ¿Hasta dónde llega el algoritmo completo? |
| Hipervolumen 3D, NSGA-II contra aleatoria | 0.39 contra 0.27 | 0.62 contra 0.62 |
| Costo mínimo, NSGA-II contra aleatoria | 7.3 contra 13.8 | 6.9 contra 7.5 |
| Mejor disponibilidad del NSGA-II | ~4.2 nueves | 7.8 nueves (el máximo posible) |
| Semillas en que gana el NSGA-II (costo-latencia / 3D) | 30 de 30 / 30 de 30 | 28 de 30 / 21 de 30 |
| Lectura | Con el mismo punto de partida, la evolución mejora mucho lo que el azar encuentra. | Un buen punto de partida lleva a los dos métodos a la zona de máxima disponibilidad; el NSGA-II sigue encontrando planes más baratos y mejores compromisos costo-latencia. Con 1000 generaciones gana en 10 de 10 (costo-latencia) y 8 de 10 (3D). |

### Escala y línea base

- **12×8 (288 genes), 30 100 evaluaciones.** Con la población uniforme, la búsqueda aleatoria no encuentra ni un plan válido. Con la variada, la aleatoria empata o supera al NSGA-II en costo-latencia, mientras el NSGA-II gana en hipervolumen 3D (24 de 30) y encuentra planes más baratos. Las 5 instancias de robustez muestran el mismo patrón en hipervolumen.
- **Regla simple.** Da un solo plan muy disponible (5 nueves) pero caro y lento (16.07; 148 ms). El frente del NSGA-II incluye planes de menos de la mitad de ese costo y planes de menor latencia, a cambio de algo de disponibilidad.

**En resumen:** buena parte de la dificultad del problema está en llegar a la zona factible y a la de alta disponibilidad, y un buen punto de partida resuelve mucho de eso. La búsqueda genética aporta lo demás: mejora con claridad lo que el azar encuentra desde el mismo punto de partida y afina el compromiso costo-latencia.
## Limitaciones

Del modelo (ver [modelo.md](modelo.md)):

- Fallas de servidores independientes; sin reasignar tráfico tras una caída.
- Colas M/M/1 por réplica; grafo de llamadas en estrella; latencia de red uniforme (25 ms, supuesto).
- Todos los parámetros son de simulación; el 12×8 se genera con semilla fija.

Del algoritmo y la evaluación:

- 30 100 evaluaciones por corrida en el 12×8 es poco para 288 genes; con más evaluaciones la ventaja del NSGA-II crece en el 6×4, y en el 12×8 no se midió más allá de 100 000 evaluaciones (3 semillas).
- El hipervolumen usa un punto de referencia fijo por escenario (latencia hasta 1000 ms); planes más lentos no suman.
- La validación exacta solo es posible en un escenario de 2 servidores y en una malla discreta.
- La interfaz en vivo solo muestra el detalle de planes de la generación actual; en repetición, el servidor reconstruye cualquier generación con la semilla.

## Pendiente al cierre

- Decidir si se publica una versión estática (solo repetición) en GitHub Pages (D24).
- Ensayo de la defensa.
