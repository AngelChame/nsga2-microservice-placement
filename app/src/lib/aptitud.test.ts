import { describe, expect, it } from 'vitest'
import { aptitud, formulaText, genAptitud, sameParams, type AptParams } from './aptitud'
import type { GenRecord, Objectives } from './types'

// Same rows and expected values as metrics.aptitud in Python (base_6x4).
const F: Objectives[] = [
  [20.24, 94.65, 1e-5], // Equilibrado
  [35.6, 102.5, 1.5e-8], // Más disponible
  [7.1, 251.7, 0.0776], // Más barato
  [11.8, 54.0, 0.01],
  [1, 1, 0.0],
]
const BASE: AptParams = { cost_ref: 54.4, latency_ref: 1000, availability: 'nueves', unav_floor: 1.5e-8 }
const PYTHON: [AptParams, number[]][] = [
  [BASE, [3.3290628311, 4.2894495894, 0.7845138399, 1.5593022123, 7.6750079435]],
  [{ ...BASE, availability: 'porcentaje' }, [66.5805908098, 54.8248920978, 65.184272966, 77.1854595069, 98.0968489994]],
  [{ ...BASE, cost_ref: 7.5, latency_ref: 100 }, [0.6944970462, 0.6723303894, 0.1621485678, 0.5046766705, 6.83509791]],
]

describe('aptitud', () => {
  it('matches the Python formula in both modes', () => {
    for (const [p, want] of PYTHON) F.forEach((f, i) => expect(aptitud(f, 0, p)).toBeCloseTo(want[i], 8))
  })

  it('gives 0 to an invalid plan', () => {
    expect(aptitud(F[0], 0.3, BASE)).toBe(0)
  })

  it('picks a different winner with nines and with percent', () => {
    const g = { gen: 0, evaluations: 4, F: F.slice(0, 4), violation: [0, 0, 0, 0], rank: [0, 0, 0, 0] } as unknown as GenRecord
    expect(genAptitud(g, BASE).top).toBe(1) // con nueves gana el más disponible
    expect(genAptitud(g, { ...BASE, availability: 'porcentaje' }).top).toBe(3) // en % gana uno barato y rápido
    const s = genAptitud(g, BASE)
    expect(s.best).toBeCloseTo(4.2894495894, 8)
    expect(s.mean).toBeCloseTo((3.3290628311 + 4.2894495894 + 0.7845138399 + 1.5593022123) / 4, 8)
  })

  it('ignores invalid plans and handles a generation without valid ones', () => {
    const g = { gen: 0, evaluations: 2, F: F.slice(0, 2), violation: [0, 1], rank: [0, 1] } as unknown as GenRecord
    expect(genAptitud(g, BASE).top).toBe(0)
    const none = { ...g, violation: [1, 1] } as GenRecord
    expect(genAptitud(none, BASE)).toEqual({ best: null, mean: null, top: null })
  })

  it('compares and prints the scales', () => {
    expect(sameParams(BASE, { ...BASE })).toBe(true)
    expect(sameParams(BASE, { ...BASE, availability: 'porcentaje' })).toBe(false)
    expect(formulaText(BASE)).toBe('nueves × 1/(1 + costo/54.4) × 1/(1 + latencia/1000 ms)')
  })
})
