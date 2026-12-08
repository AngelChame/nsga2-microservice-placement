// Product fitness of the course, with adjustable scales. It is the same formula as
// `aptitud` in src/microgen/metrics.py, and the server sends the default scales. It only
// re-scores plans that the server already evaluated: the model and NSGA-II stay in Python.
import type { GenRecord, Objectives } from './types'

export type AptMode = 'nueves' | 'porcentaje'

export interface AptParams {
  cost_ref: number // costo que cuenta como "1" (por defecto, el plan más caro del escenario)
  latency_ref: number // latencia en ms que cuenta como "1" (por defecto 1000)
  availability: AptMode // la disponibilidad entra como nueves o como porcentaje
  unav_floor: number // piso de la indisponibilidad (la mejor posible del escenario)
}

/** Aptitud = disponibilidad × 1/(1 + costo/costo_ref) × 1/(1 + latencia/latencia_ref); 0 si es inválido. */
export function aptitud(f: Objectives, violation: number, p: AptParams): number {
  if (violation > 0) return 0
  const u = Math.min(1, Math.max(f[2], p.availability === 'nueves' ? p.unav_floor : 0))
  const disp = p.availability === 'nueves' ? -Math.log10(u) : 100 * (1 - u)
  return disp / (1 + f[0] / p.cost_ref) / (1 + f[1] / p.latency_ref)
}

export interface GenAptitud {
  best: number | null // mejor aptitud de los planes válidos
  mean: number | null // promedio de los válidos
  top: number | null // índice del plan con la mejor aptitud
}

export function genAptitud(g: GenRecord, p: AptParams): GenAptitud {
  let best = -Infinity
  let top = -1
  let sum = 0
  let n = 0
  g.F.forEach((f, i) => {
    if (g.violation[i] > 0) return
    const a = aptitud(f, 0, p)
    sum += a
    n++
    if (a > best) {
      best = a
      top = i
    }
  })
  return n ? { best, mean: sum / n, top } : { best: null, mean: null, top: null }
}

export const sameParams = (a: AptParams | null, b: AptParams | null): boolean =>
  !!a && !!b && a.cost_ref === b.cost_ref && a.latency_ref === b.latency_ref && a.availability === b.availability

/** The formula with the current scales, for the interface. */
export function formulaText(p: AptParams): string {
  const disp = p.availability === 'nueves' ? 'nueves' : 'disponibilidad en %'
  return `${disp} × 1/(1 + costo/${+p.cost_ref.toFixed(2)}) × 1/(1 + latencia/${+p.latency_ref.toFixed(1)} ms)`
}
