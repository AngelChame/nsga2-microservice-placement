import { describe, expect, it } from 'vitest'
import { coverage, dominates, fmtAvailability, gridFromDetail, nines, niceTicks, rackRows, staircase } from './format'
import type { Objectives, PlanDetail } from './types'

describe('format', () => {
  it('counts nines and formats availability', () => {
    expect(nines(1e-5)).toBeCloseTo(5)
    expect(nines(0)).toBe(12)
    expect(fmtAvailability(0.05)).toBe('95.0 %')
    expect(fmtAvailability(1e-5)).toBe('99.999 %')
  })

  it('keeps the plane staircase', () => {
    const pts = [
      [1, 5],
      [2, 3],
      [3, 4],
      [4, 1],
    ]
    expect(staircase(pts, (p) => p[0], (p) => p[1])).toEqual([[1, 5], [2, 3], [4, 1]])
    expect(staircase(pts, (p) => p[0], (p) => p[1], true)).toEqual([[1, 5]])
  })

  it('dominance and coverage', () => {
    const a: Objectives = [1, 1, 1]
    const b: Objectives = [2, 1, 1]
    expect(dominates(a, b)).toBe(true)
    expect(dominates(a, a)).toBe(false)
    expect(coverage([a], [a, b, [0, 9, 9]])).toBeCloseTo(2 / 3)
  })

  it('builds the plan grid from the server detail', () => {
    const d = {
      replicas: [{ service: 1, server: 0, cpu: 1.5, traffic_share: 1, utilization: 0.4, latency_ms: 9, overloaded: false }],
    } as PlanDetail
    const g = gridFromDetail(d, 2, 2)
    expect(g.exist).toEqual([[false, false], [true, false]])
    expect(g.cpu[1][0]).toBe(1.5)
  })

  it('makes round ticks', () => {
    expect(niceTicks(0, 100, 5)).toEqual([0, 20, 40, 60, 80, 100])
  })

  it('gives every replica of a rack at least one row', () => {
    // the case of the screenshot: five small replicas on one server, 3.1 CPU in total
    const rows = rackRows([0.6, 0.6, 0.6, 0.7, 0.6, 0], 8)
    expect(rows.filter((n) => n > 0)).toHaveLength(5)
    expect(rows[5]).toBe(0)
    expect(rows.reduce((a, b) => a + b, 0)).toBe(5)
    // big replicas keep about one row per CPU
    expect(rackRows([4, 2, 0], 8)).toEqual([4, 2, 0])
    // never more rows than the rack has
    expect(rackRows([4, 4, 4, 0.5], 8).reduce((a, b) => a + b, 0)).toBe(8)
    expect(rackRows([4, 4, 4, 0.5], 8)[3]).toBe(1)
    // more replicas than rows: the largest ones keep a row
    const many = rackRows([0.5, 0.6, 0.7, 0.8, 0.9, 1, 1.1, 1.2, 1.3], 8)
    expect(many[0]).toBe(0)
    expect(many.reduce((a, b) => a + b, 0)).toBe(8)
    expect(rackRows([0, 0], 8)).toEqual([0, 0])
  })
})
