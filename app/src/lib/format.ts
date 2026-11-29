import type { Objectives, PlanDetail, PlanGrid } from './types'

export const nines = (u: number): number => Math.max(0, Math.min(12, -Math.log10(Math.max(u, 1e-12))))

/** Availability as a percentage with as many decimals as its nines need. */
export function fmtAvailability(u: number): string {
  if (nines(u) >= 9) return '≥ 99.9999999 %'
  const d = Math.max(1, Math.min(6, Math.ceil(nines(u)) - 2))
  return `${((1 - u) * 100).toFixed(d)} %`
}

export const fmtNum = (v: number, digits: number): string =>
  v.toLocaleString('es-MX', { minimumFractionDigits: digits, maximumFractionDigits: digits })

export function emptyGrid(S: number, M: number): PlanGrid {
  const z = () => Array.from({ length: S }, () => new Array<number>(M).fill(0))
  return { exist: Array.from({ length: S }, () => new Array<boolean>(M).fill(false)), cpu: z(), share: z() }
}

export function gridFromDetail(d: PlanDetail, S: number, M: number): PlanGrid {
  const g = emptyGrid(S, M)
  for (const r of d.replicas) {
    g.exist[r.service][r.server] = true
    g.cpu[r.service][r.server] = r.cpu
    g.share[r.service][r.server] = r.traffic_share
  }
  return g
}

/** Points that nobody beats in the plane (min x, and min y or max y), sorted by x. */
export function staircase<T>(pts: T[], x: (p: T) => number, y: (p: T) => number, maximize = false): T[] {
  const sorted = [...pts].sort((a, b) => x(a) - x(b) || (maximize ? y(b) - y(a) : y(a) - y(b)))
  const out: T[] = []
  let best = maximize ? -Infinity : Infinity
  for (const p of sorted) {
    const v = y(p)
    if (maximize ? v > best : v < best) {
      out.push(p)
      best = v
    }
  }
  return out
}

export const dominates = (a: Objectives, b: Objectives): boolean =>
  a[0] <= b[0] && a[1] <= b[1] && a[2] <= b[2] && (a[0] < b[0] || a[1] < b[1] || a[2] < b[2])

/** Fraction of B weakly dominated by some point of A. */
export function coverage(A: Objectives[], B: Objectives[]): number {
  if (!A.length || !B.length) return 0
  const weak = (a: Objectives, b: Objectives) => a[0] <= b[0] && a[1] <= b[1] && a[2] <= b[2]
  return B.filter((b) => A.some((a) => weak(a, b))).length / B.length
}

export function niceTicks(lo: number, hi: number, n: number): number[] {
  const span = hi - lo || 1
  const step0 = Math.pow(10, Math.floor(Math.log10(span / n)))
  const step = ([1, 2, 5, 10].find((m) => span / (step0 * m) <= n) ?? 10) * step0
  const out: number[] = []
  for (let v = Math.ceil(lo / step) * step; v <= hi + 1e-9; v += step) out.push(+v.toFixed(6))
  return out
}
