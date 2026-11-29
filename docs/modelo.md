# Modelo matemático

Especificación del evaluador (`src/microgen/evaluator.py`). Todos los números son de simulación.

## Codificación del individuo

Un plan es un vector de **3·S·M reales en [0, 1]** (72 genes en el escenario base de 6 servicios y 4 servidores), leído como tres matrices S×M, en este orden y fila por servicio:

| Gen | Significado | Decodificación |
|---|---|---|
| `x_ij` (presencia) | ¿existe réplica del servicio i en el servidor j? | existe si `x_ij ≥ 0.5` |
| `c_ij` (CPU) | CPU de esa réplica | `cpu_min + (cpu_max − cpu_min)·gen`, en el base [0.5, 4] |
| `w_ij` (tráfico) | peso de tráfico de esa réplica | se normaliza entre las réplicas existentes del servicio |

**Reparación al decodificar:** si un servicio queda sin réplicas, se crea la del servidor con mayor `x_ij`. Solo la presencia produce un "salto" (sí/no); CPU y tráfico son continuos.

## Parámetros (fijos, vienen del escenario)

`λ` tráfico total (req/s) · `k_i` tasa de servicio por CPU · `v_i` razón de visitas · `price_j` precio por CPU · `a_j` disponibilidad del servidor · `cap_j` capacidad de CPU · `fixed` costo fijo por réplica · `net` latencia de red entre servidores distintos (ms) · `ucap` utilización máxima por réplica.

## Objetivos (todos se minimizan)

Sea `f_ij = w_ij / Σ_j w_ij` la fracción de tráfico de la réplica (i, j) entre las réplicas existentes.

1. **Costo** = `Σ_ij c_ij·price_j + fixed·(número de réplicas)`.
2. **Latencia** (ms) = `Σ_i v_i Σ_j f_ij·W_ij` + red, con una cola M/M/1 por réplica: `λ_ij = λ·v_i·f_ij`, `μ_ij = k_i·c_ij`, `W_ij = 1000/(μ_ij − λ_ij)`.
   - **Red:** el servicio 0 (frontend) llama a todos los demás. Para cada i ≥ 1 se suma `v_i·P_dif(i)·net`, con `P_dif(i) = Σ_{a≠b} f_0a·f_ib`, la probabilidad de que frontend y servicio i queden en servidores distintos.
3. **Indisponibilidad** = suma de la probabilidad de los 2^M estados de los servidores (arriba o caído) en los que algún servicio se queda sin réplica viva. La probabilidad de un estado es el producto de `a_j` (arriba) y `1 − a_j` (caído). Se suma directamente, en lugar de calcular `1 − A`, para no perder precisión cuando A es casi 1.

## Restricciones y violación

Un plan es factible si su violación total es 0. La violación suma:

- **Servicio sin réplica:** 1 por cada servicio sin réplicas (solo puede ocurrir si se evalúa un plan sin decodificarlo, porque la decodificación repara).
- **Capacidad:** `Σ_j max(Σ_i c_ij − cap_j, 0)`.
- **Utilización:** por cada réplica con `λ_ij ≥ ucap·μ_ij`, el exceso relativo `(λ_ij − ucap·μ_ij)/μ_ij`. A esa réplica se le asigna una latencia de penalización de 10 000 ms, porque la fórmula M/M/1 no es válida.

El NSGA-II usa dominancia con restricciones (regla de Deb): un plan factible siempre gana a uno infactible y, entre infactibles, gana el de menor violación.

## Supuestos y limitaciones

1. Los servidores fallan de forma independiente.
2. No se reasigna tráfico tras una caída: la disponibilidad no considera la sobrecarga de las réplicas sobrevivientes.
3. M/M/1 supone llegadas y servicios exponenciales y colas independientes.
4. Grafo de llamadas en estrella: el frontend llama a todos; no hay llamadas entre servicios secundarios.
5. Latencia de red uniforme entre servidores distintos (25 ms en el base, supuesto). Con 4 ms la latencia casi no choca con la disponibilidad.
6. La disponibilidad se satura cerca de 99.99 %: conviene graficarla en "nueves", `−log10(indisponibilidad)`.

## Casos de verificación

Escenario de juguete: 3 servicios (k = 120, 90, 60; v = 1, 0.8, 0.2), 2 servidores (precio 1.0 y 1.3; disponibilidad 95 % y 99 %; capacidad 8), λ = 80, fixed = 0.5, **net = 4 ms**, 1 CPU por réplica, pesos iguales. Están en `tests/test_evaluator.py`.

| Caso | Costo | Latencia (ms) | Disponibilidad | Nota |
|---|---|---|---|---|
| A: todo en S1 | 4.50 | 60.3 | 95.000 % | |
| B: todo en S2 | 5.40 | 60.3 | 99.000 % | |
| C: frontend y pagos en S1, catálogo en S2 | 4.80 | 63.5 | 94.050 % | dominado por A |
| D: todo replicado en ambos | 9.90 | 32.1 | 99.950 % | |
| E: frontend con 0.5 CPU | 4.00 | ≈ 10 035 | 95.000 % | infactible (μ < λ) |

En el escenario base, el plan de la regla simple (cada servicio en S3 y S4, pesos iguales, CPU para ~60 % de utilización) da costo 16.07, latencia 148.4 ms e indisponibilidad 1.0·10⁻⁵. Otros límites comprobados: el plan más caro posible cuesta 54.4 y el plan factible más barato ≈ 6.45 (todo en S1).

Además, la versión vectorizada se compara en las pruebas contra una implementación escalar de referencia (`tests/reference_evaluator.py`, la versión verificada a mano) sobre cientos de genomas al azar, en 6×4 y en 12×8.

## Tamaño del espacio de búsqueda

| Concepto | 6 servicios × 4 servidores | 12 servicios × 8 servidores |
|---|---|---|
| Subconjuntos de servidores por servicio | 2⁴ − 1 = 15 | 2⁸ − 1 = 255 |
| Solo colocación | 15⁶ = 11 390 625 | 255¹² ≈ 7.6·10²⁸ |
| Opciones por par (ausente, u 8 niveles de CPU × 5 de tráfico) | 41 | 41 |
| Espacio discretizado | 41²⁴ ≈ 10³⁸·⁷ | 41⁹⁶ ≈ 10¹⁵⁴·⁸ |

Con CPU y tráfico continuos, las combinaciones son infinitas.
