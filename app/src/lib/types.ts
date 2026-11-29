// Shapes of what the Python server sends (see src/microgen/runlog.py and server.py).

export type Objectives = [number, number, number] // cost, latency_ms, unavailability

export interface Picks {
  cheapest: number
  fastest: number
  most_available: number
  balanced: number
}
export type PickKey = keyof Picks

export interface GenStats {
  n_feasible: number
  front_size: number
  best: (number | null)[]
  mean: (number | null)[]
  min_violation: number | null
  archive_size?: number
  hv2d?: number
  hv3d?: number
  picks?: Picks | null
}

export interface GenRecord {
  gen: number
  evaluations: number
  stats: GenStats
  F: Objectives[]
  violation: number[]
  rank: number[]
}

export interface ScenarioDoc {
  name: string
  description: string
  services: { name: string; k: number; v: number }[]
  servers: { name: string; price: number; availability: number; capacity: number }[]
  params: {
    traffic: number
    fixed_cost: number
    network_latency_ms: number
    max_utilization: number
    cpu_min: number
    cpu_max: number
  }
  rule?: { F: Objectives; feasible: boolean; detail?: PlanDetail }
}

export interface RunDoc {
  format: 'microgen-run'
  version: number
  meta: {
    config: Record<string, number | string | null>
    scenario: ScenarioDoc
    evaluations: number
    generations: number
    elapsed_s: number
  }
  generations: GenRecord[]
}

export interface RunSummary {
  id: string
  scenario: string
  generations: number
  evaluations: number
  seed: number
  created_utc: string
}

export interface Replica {
  service: number
  server: number
  cpu: number
  traffic_share: number
  utilization: number
  latency_ms: number
  overloaded: boolean
}

export interface PlanDetail {
  cost: number
  latency_ms: number
  unavailability: number
  feasible: boolean
  replicas: Replica[]
  servers: { server: number; cpu_used: number; capacity: number }[]
  genes: number[]
  gen?: number
  index?: number
}

export interface Baseline {
  fronts: { gen: number; F: Objectives[] }[]
  hv2d: number[]
  hv3d: number[]
}

/** Dense matrices of a plan, used by the cluster, the genome and the tables. */
export interface PlanGrid {
  exist: boolean[][]
  cpu: number[][]
  share: number[][]
}
