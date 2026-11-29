# Entrega: salidas, hallazgos y limitaciones

Todos los números de esta página salen de `make reproduce` (30 semillas por configuración, salvo donde se indica) y son de simulación. El detalle está en [resultados/reporte.md](resultados/reporte.md).

## Salidas que pide el formulario

| Salida registrada | Dónde está |
|---|---|
| Gráficas de evolución de la aptitud (mejor y promedio por generación) | `docs/resultados/evolucion.png`; en la interfaz, pestaña Convergencia |
| Frente de Pareto: costo contra latencia y costo contra disponibilidad | `docs/resultados/frentes.png`; en la interfaz, panel Frente de Pareto con los dos ejes |
| Tres mejores individuos (más barato, más rápido, más disponible) | tabla "Planes destacados" del reporte, más el plan Equilibrado (knee point) |
| Por individuo: tabla servicio × servidor con CPU y % de tráfico | reporte, "Despliegue de cada plan"; en la interfaz, pestaña Despliegue |
| Mapa de calor del uso de CPU por servidor | `docs/resultados/mapas_cpu.png`; en la interfaz, el clúster 3D |
| Tabla comparativa de costo, latencia y disponibilidad | reporte, "Planes destacados" |
| Comparación contra soluciones aleatorias y una regla simple, con las mismas evaluaciones | reporte, "Comparación con las líneas base" y "Experimentos con varias semillas"; en la interfaz, pestaña Comparación |
| Resumen de ejecución (evaluaciones, generaciones, tiempo) | reporte, "Resumen de ejecución" |

## Hallazgos principales

1. **El NSGA-II está validado.** En el escenario reducido discretizado (175 616 planes) encuentra en promedio el 87 % de los planes del frente exacto y el 99.6 % de su hipervolumen, evaluando el 11 % del espacio. Frente al NSGA-II de pymoo, con la misma población inicial uniforme, población y generaciones, alcanza el mismo hipervolumen (10 semillas, diferencia no significativa).
2. **Con la misma población inicial uniforme, el NSGA-II gana con claridad a la búsqueda aleatoria** en el 6×4: hipervolumen 3D 0.39 contra 0.27, costo mínimo 7.3 contra 13.8, y gana en las 30 semillas (Wilcoxon, p ≈ 1e-9).
3. **La población inicial variada (D38) cambia la comparación.** Con ella el NSGA-II llega al máximo de disponibilidad (7.8 nueves) y su hipervolumen 3D sube de 0.39 a 0.62. Pero la búsqueda aleatoria con ese mismo muestreo también mejora mucho (0.62): en el 6×4 el NSGA-II sigue ganando en costo-latencia (28 de 30 semillas) y en el plan más barato, con una ventaja pequeña en hipervolumen 3D (21 de 30, p = 0.04). Con más tiempo la ventaja crece: a 1000 generaciones gana en las 10 semillas en costo-latencia y en 8 de 10 en hipervolumen 3D.
4. **En el 12×8 (288 genes) y 30 100 evaluaciones, la búsqueda aleatoria con el muestreo variado empata o supera al NSGA-II en costo-latencia**, aunque el NSGA-II gana en hipervolumen 3D (24 de 30) y encuentra planes más baratos. Con la población uniforme, la búsqueda aleatoria no encuentra ni un plan válido en el 12×8.
5. **La regla simple** da un solo plan muy disponible (5 nueves) pero caro y lento (16.07; 148 ms); el frente del NSGA-II incluye planes de menos de la mitad de ese costo y planes de menor latencia, a cambio de algo de disponibilidad.

Lectura honesta: buena parte de la dificultad del problema está en llegar a la zona factible y a la de alta disponibilidad. Un muestreo inicial bien pensado resuelve gran parte de eso; el NSGA-II aporta sobre todo en afinar el compromiso costo-latencia y en encontrar los planes más baratos.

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
