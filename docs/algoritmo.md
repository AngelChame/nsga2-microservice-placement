# Algoritmo y métricas

## NSGA-II (`src/microgen/nsga2.py`)

Implementación propia de NSGA-II (Deb et al., 2002), sin librerías de optimización.

| Pieza | Elección | Valor por defecto |
|---|---|---|
| Representación | 3·S·M reales en [0, 1] (ver [modelo](modelo.md)) | 72 genes en 6×4 |
| Población inicial | densidad de réplicas y escala de CPU sorteadas por individuo (`sampling: varied`); también `uniform` | 100 individuos |
| Restricciones | dominancia con restricciones (regla de Deb): factible gana a infactible; entre infactibles, menor violación | |
| Ordenamiento | frentes no dominados + distancia de crowding medida en (costo, latencia, log10 indisponibilidad) | |
| Selección | torneo binario: menor rango; a igual rango, mayor crowding | |
| Cruza | SBX acotada a [0, 1] (forma del código de referencia de NSGA-II): por pareja con prob. 0.9, cada gen con prob. 0.5, intercambio de hijos con prob. 0.5 | η = 15 |
| Mutación | polinomial acotada (Deb), prob. 1/n por gen | η = 20 |
| Reemplazo | (μ + λ): padres e hijos juntos, se quedan los mejores por rango y crowding | |
| Resultado | archivo externo con todos los planes factibles no dominados que evaluó (la población es lo que se anima) | |
| Semilla | `numpy.random.default_rng(seed)`; misma semilla, misma corrida bit por bit | |

También está disponible la mutación gaussiana del prototipo en JavaScript (`--mutation gaussian`).

### Población inicial y archivo externo

Con genes uniformes casi ningún plan inicial es denso y con poca CPU, que es donde están los planes más disponibles (todas las réplicas caben en 8 CPU por servidor). El NSGA-II no llegaba a esa zona: su mejor disponibilidad media era ~4.2 nueves, frente a los 5 de la regla simple. Con la población inicial de densidad y escala variadas llega al máximo posible (7.8 nueves en el 6×4).

La búsqueda aleatoria usa el mismo muestreo y guarda todos sus no dominados, por eso el NSGA-II también guarda los suyos en un archivo externo: así ambos métodos se comparan con el mismo presupuesto, el mismo muestreo y el mismo criterio de "qué encontró".

La distancia de crowding se mide con la indisponibilidad en log10: la dominancia no cambia, pero los planes se reparten por "nueves" y el extremo más disponible del frente no se vacía.

### Por qué SBX acotada y mutación polinomial

La primera versión recortaba (clip) los hijos de una SBX sin límites a [0, 1], con mutación gaussiana (σ = 0.1, prob. 0.05). Al compararla contra el NSGA-II de pymoo con la misma población y generaciones (control del plan), alcanzaba solo ~0.28 de hipervolumen 3D frente a ~0.34 de pymoo. Al cambiar a la SBX acotada, ambas mutaciones quedan a la par de pymoo (10 semillas, población 80, 150 generaciones):

| Variante | Hipervolumen 3D (media ± desv.) |
|---|---|
| SBX acotada + polinomial (por defecto) | 0.348 ± 0.037 |
| SBX acotada + gaussiana | 0.350 ± 0.039 |
| pymoo NSGA-II (por defecto) | 0.342 ± 0.046 |

Las diferencias entre las tres no son significativas (Mann-Whitney, p > 0.5). Se eligió la polinomial porque es el operador estándar del NSGA-II original. La prueba `tests/test_baselines.py::test_own_nsga2_is_on_par_with_pymoo` mantiene este control.

## Líneas base (`src/microgen/baselines.py`)

- **Búsqueda aleatoria:** genomas uniformes con exactamente las mismas evaluaciones que el NSGA-II; se guarda el archivo de planes factibles no dominados.
- **Regla simple:** cada servicio replicado en los 2 servidores más disponibles (empates: el más barato), pesos iguales y CPU para ~60 % de utilización por réplica, acotada al rango de CPU. En el escenario base: costo 16.07, latencia 148.4 ms, disponibilidad 99.999 %.

## Métricas (`src/microgen/metrics.py`)

- **Espacio transformado:** costo, latencia y log10(indisponibilidad). La indisponibilidad abarca varios órdenes de magnitud; sin el logaritmo, todo plan arriba de 99.9 % parecería igual.
- **Punto de referencia por escenario:** costo de 0 al plan más caro posible (54.4 en el base), latencia de 0 a 1000 ms, log10(indisponibilidad) del mejor valor posible (una réplica en cada servidor) a 0 (100 % de indisponibilidad). Con eso, el hipervolumen queda normalizado en [0, 1].
- **Hipervolumen 2D** (costo-latencia, el que se ve en pantalla) y **3D** (los tres objetivos), propios. Se verifican contra pymoo en las pruebas (error relativo < 1e-10).
- **Cobertura C(A, B):** fracción de B dominada débilmente por algún plan de A.
- **Plan Equilibrado (knee point):** el plan del frente más cercano al ideal después de escalar cada objetivo a [0, 1] sobre el propio frente (indisponibilidad en log10).
- **Extremos:** más barato, más rápido y más disponible (empates por costo).

## Comparación rápida

```bash
uv run microgen compare base_6x4 --seed 1
```

Corre el NSGA-II, la búsqueda aleatoria con las mismas evaluaciones y la regla simple, e imprime el tamaño del frente, los hipervolúmenes, los mejores valores, la cobertura y los cuatro planes destacados. El experimento con 30 semillas y prueba de Wilcoxon es parte del hito 5.
