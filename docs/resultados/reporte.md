# Resultados de MicroGen

> Generado con `microgen report` (o `make reproduce`). Todos los números son de simulación. No editar a mano.

Corrida de referencia: escenario `base_6x4` (6 servicios × 4 servidores, 72 genes), población 100, 300 generaciones, semilla 1.

## Resumen de ejecución

| Medida | Valor |
| --- | ---: |
| Evaluaciones | 30,100 |
| Generaciones | 300 |
| Tiempo del NSGA-II | 2.15 s |
| Tiempo de la búsqueda aleatoria (mismas evaluaciones) | 0.96 s |
| Planes en el frente final | 296 |

## Evolución de la aptitud

![Evolución](evolucion.png)

## Frentes de Pareto

![Frentes](frentes.png)

Los puntos son todos los planes no dominados en los tres objetivos; la línea une los que nadie supera en ese plano. Ambos métodos usan las mismas evaluaciones y el mismo muestreo inicial.

## Planes destacados

Más barato, más rápido y más disponible son los extremos del frente; Equilibrado es el knee point (D19).

| Plan | Costo | Latencia (ms) | Disponibilidad | Réplicas |
| --- | ---: | ---: | ---: | ---: |
| Más barato | 7.10 | 251.7 | 92.1500 % | 6 |
| Más rápido | 14.19 | 37.0 | 99.0000 % | 6 |
| Más disponible | 35.60 | 102.5 | 100.0000 % | 24 |
| Equilibrado | 20.24 | 94.6 | 99.9990 % | 12 |
| Regla simple | 16.07 | 148.4 | 99.9990 % | 12 |

![Mapas de calor de CPU](mapas_cpu.png)

### Despliegue de cada plan (CPU y porcentaje del tráfico del servicio)

**Más barato**

| Servicio | S1 | S2 | S3 | S4 |
| --- | ---: | ---: | ---: | ---: |
| Frontend | 0.95 CPU · 100 % | · | · | · |
| Login | 0.64 CPU · 100 % | · | · | · |
| Catálogo | 0.78 CPU · 100 % | · | · | · |
| Carrito | · | 0.54 CPU · 100 % | · | · |
| Pagos | · | 0.55 CPU · 100 % | · | · |
| Notificaciones | 0.53 CPU · 100 % | · | · | · |

**Más rápido**

| Servicio | S1 | S2 | S3 | S4 |
| --- | ---: | ---: | ---: | ---: |
| Frontend | · | · | 1.48 CPU · 100 % | · |
| Login | · | · | 1.31 CPU · 100 % | · |
| Catálogo | · | · | 1.61 CPU · 100 % | · |
| Carrito | · | · | 1.73 CPU · 100 % | · |
| Pagos | · | · | 0.93 CPU · 100 % | · |
| Notificaciones | · | · | 0.94 CPU · 100 % | · |

**Más disponible**

| Servicio | S1 | S2 | S3 | S4 |
| --- | ---: | ---: | ---: | ---: |
| Frontend | 0.58 CPU · 22 % | 1.01 CPU · 9 % | 1.33 CPU · 44 % | 0.58 CPU · 25 % |
| Login | 0.61 CPU · 1 % | 0.53 CPU · 33 % | 1.06 CPU · 22 % | 0.54 CPU · 44 % |
| Catálogo | 0.55 CPU · 8 % | 0.95 CPU · 22 % | 0.61 CPU · 33 % | 0.68 CPU · 37 % |
| Carrito | 0.67 CPU · 21 % | 0.92 CPU · 15 % | 0.74 CPU · 7 % | 0.66 CPU · 58 % |
| Pagos | 0.86 CPU · 25 % | 0.67 CPU · 55 % | 0.70 CPU · 15 % | 0.64 CPU · 6 % |
| Notificaciones | 0.69 CPU · 38 % | 1.05 CPU · 44 % | 0.73 CPU · 14 % | 0.64 CPU · 5 % |

**Equilibrado**

| Servicio | S1 | S2 | S3 | S4 |
| --- | ---: | ---: | ---: | ---: |
| Frontend | · | · | 1.39 CPU · 94 % | 0.61 CPU · 6 % |
| Login | · | · | 0.50 CPU · 46 % | 0.61 CPU · 54 % |
| Catálogo | · | · | 0.62 CPU · 46 % | 0.86 CPU · 54 % |
| Carrito | · | · | 0.62 CPU · 49 % | 0.99 CPU · 51 % |
| Pagos | · | · | 0.86 CPU · 75 % | 0.61 CPU · 25 % |
| Notificaciones | · | · | 0.73 CPU · 33 % | 0.56 CPU · 67 % |

## Comparación con las líneas base (misma corrida)

| Método | Frente | HV 2D | HV 3D | Mejor costo | Mejor latencia | Mejor disponibilidad |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| NSGA-II | 296 | 0.8323 | 0.6231 | 7.10 | 37.0 | 100.0000 % |
| Búsqueda aleatoria | 363 | 0.8234 | 0.6192 | 7.62 | 35.5 | 100.0000 % |
| Regla simple | 1 | 0.5999 | 0.3834 | 16.07 | 148.4 | 99.9990 % |

El frente del NSGA-II cubre el 87 % del frente aleatorio, y el aleatorio cubre el 3 % del NSGA-II.

## Experimentos con varias semillas

### Hipervolumen 3D con varias semillas

Mismas evaluaciones para el NSGA-II y la búsqueda aleatoria (semillas pareadas). La última columna es la prueba de Wilcoxon de rangos con signo, unilateral (H₁: el NSGA-II es mayor), y cuántas corridas gana el NSGA-II.

| Experimento | Semillas | NSGA-II | Aleatoria | Regla simple | p (gana) |
| --- | ---: | ---: | ---: | ---: | ---: |
| base: base_6x4 · población 100, 300 generaciones | 30 | 0.6244 ± 0.0118 | 0.6203 ± 0.0029 | 0.3834 | 4.2e-02 (21/30) |
| grande: grande_12x8 · población 100, 300 generaciones | 30 | 0.4438 ± 0.0187 | 0.4399 ± 0.0027 | 0.2787 | 8.2e-03 (24/30) |
| red_4ms: base_6x4+network_latency_ms=4 · población 100, 300 generaciones | 30 | 0.6282 ± 0.0197 | 0.6372 ± 0.0029 | 0.3933 | 9.9e-01 (12/30) |
| operadores: base_6x4 · SBX + polinomial | 30 | 0.6244 ± 0.0118 | 0.6203 ± 0.0029 | 0.3834 | 4.2e-02 (21/30) |
| operadores: base_6x4 · SBX + gaussiana | 30 | 0.6247 ± 0.0142 | 0.6203 ± 0.0029 | 0.3834 | 7.7e-03 (22/30) |
| poblacion: base_6x4 · población 50, 600 generaciones | 10 | 0.5811 ± 0.0396 | 0.6199 ± 0.0021 | 0.3834 | 1.0e+00 (1/10) |
| poblacion: base_6x4 · población 100, 300 generaciones | 10 | 0.6246 ± 0.0079 | 0.6200 ± 0.0022 | 0.3834 | 4.2e-02 (8/10) |
| poblacion: base_6x4 · población 200, 150 generaciones | 10 | 0.6305 ± 0.0153 | 0.6199 ± 0.0021 | 0.3834 | 6.5e-02 (8/10) |
| robustez: grande_12x8_r1 · población 100, 300 generaciones | 10 | 0.4466 ± 0.0226 | 0.4436 ± 0.0030 | 0.2854 | 1.4e-01 (7/10) |
| robustez: grande_12x8_r2 · población 100, 300 generaciones | 10 | 0.4390 ± 0.0165 | 0.4385 ± 0.0027 | 0.2701 | 4.2e-01 (6/10) |
| robustez: grande_12x8_r3 · población 100, 300 generaciones | 10 | 0.4501 ± 0.0095 | 0.4438 ± 0.0030 | 0.2810 | 4.2e-02 (8/10) |
| robustez: grande_12x8_r4 · población 100, 300 generaciones | 10 | 0.4422 ± 0.0168 | 0.4391 ± 0.0030 | 0.2793 | 2.8e-01 (6/10) |
| robustez: grande_12x8_r5 · población 100, 300 generaciones | 10 | 0.4626 ± 0.0105 | 0.4543 ± 0.0033 | 0.2951 | 1.4e-02 (9/10) |

### Mejores valores alcanzados (media ± desviación)

| Experimento · método | Costo | Latencia (ms) | Disponibilidad (nueves) | Tamaño del frente |
| --- | ---: | ---: | ---: | ---: |
| base · NSGA-II | 6.95 ± 0.28 | 35.7 ± 2.3 | 7.82 ± 0.00 | 433 |
| base · Aleatoria | 7.54 ± 0.18 | 35.7 ± 1.5 | 7.82 ± 0.00 | 325 |
| grande · NSGA-II | 16.13 ± 1.03 | 116.4 ± 7.5 | 11.70 ± 0.79 | 754 |
| grande · Aleatoria | 16.18 ± 0.45 | 109.4 ± 3.3 | 12.00 ± 0.00 | 468 |
| red_4ms · NSGA-II | 7.03 ± 0.28 | 20.8 ± 1.6 | 7.78 ± 0.23 | 604 |
| red_4ms · Aleatoria | 7.54 ± 0.18 | 18.3 ± 1.0 | 7.82 ± 0.00 | 431 |

### Validación contra el frente exacto

En el escenario reducido discretizado hay 175,616 planes (83,756 válidos) y el frente exacto tiene 32 planes (fuerza bruta en 4.6 s). El NSGA-II, sobre la misma malla y con 20,100 evaluaciones por corrida (11 % del espacio), en 30 semillas:

| Medida | Media ± desviación |
| --- | ---: |
| Planes del frente exacto encontrados | 0.868 ± 0.113 |
| Frente exacto cubierto (débilmente dominado) | 0.868 ± 0.113 |
| Hipervolumen 3D respecto al exacto | 0.9964 ± 0.0113 |

![Convergencia](convergencia.png)

