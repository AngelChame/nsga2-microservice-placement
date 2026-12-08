import { api, LiveClient } from './api'
import { aptitud, genAptitud, type AptParams, type GenAptitud } from './aptitud'
import { emptyGrid, gridFromDetail } from './format'
import type { Baseline, GenRecord, Objectives, PickKey, PlanDetail, PlanGrid, RunSummary, ScenarioDoc } from './types'

export type SelKey = PickKey | 'rule' | 'click' | 'empty'
export type Tab = 'conv' | 'cmp' | 'dep' | 'scn'

export const PICKS: [SelKey, string][] = [
  ['balanced', 'Equilibrado'],
  ['cheapest', 'Más barato'],
  ['fastest', 'Más rápido'],
  ['most_available', 'Más disponible'],
  ['aptitud', 'Mejor aptitud'],
  ['rule', 'Regla simple'],
]

/** Whole interface state. The interface never recomputes the model: it asks the server.
 *  The only thing it re-scores is the product fitness, when the user changes its scales. */
export class AppState {
  mode = $state<'guide' | 'explore'>('guide')
  step = $state(0)
  seen = $state<number[]>([0])
  runs = $state<RunSummary[]>([])
  runId = $state<string | null>(null)
  scenario = $state.raw<ScenarioDoc | null>(null)
  gens = $state.raw<GenRecord[]>([])
  totalGens = $state(0)
  baseline = $state.raw<Baseline | null>(null)
  g = $state(0)
  playing = $state(false)
  speed = $state(1)
  selKey = $state<SelKey>('balanced')
  selIdx = $state<number | null>(null)
  detail = $state.raw<PlanDetail | null>(null)
  detailNote = $state('')
  down = $state<number[]>([])
  yAxis = $state<'lat' | 'av'>('lat')
  tab = $state<Tab>('conv')
  error = $state<string | null>(null)
  loading = $state(true)
  live = $state(false)
  liveRunning = $state(false)
  aptDefault = $state.raw<AptParams | null>(null) // escalas de la corrida (las del servidor)
  apt = $state.raw<AptParams | null>(null) // escalas que se usan ahora
  /** Product fitness of every generation with the current scales: best, mean and winner. */
  aptGens = $derived.by<GenAptitud[]>(() => {
    const p = this.apt
    return p ? this.gens.map((g) => genAptitud(g, p)) : []
  })
  private client: LiveClient | null = null
  private cache = new Map<string, PlanDetail>()
  private request = 0

  get S(): number {
    return this.scenario?.services.length ?? 0
  }
  get M(): number {
    return this.scenario?.servers.length ?? 0
  }
  get gen(): GenRecord | undefined {
    return this.gens[this.g]
  }
  get lastGen(): number {
    return Math.max(0, this.gens.length - 1)
  }
  get selectedF(): Objectives | null {
    if (this.selKey === 'rule') return this.scenario?.rule?.F ?? null
    const i = this.selectedIndex
    return i === null || !this.gen ? null : this.gen.F[i]
  }
  get selectedIndex(): number | null {
    if (this.selKey === 'click') return this.selIdx
    if (this.selKey === 'rule' || this.selKey === 'empty') return null
    if (this.selKey === 'aptitud' && this.apt) return this.aptGens[this.g]?.top ?? null
    return this.gen?.stats.picks?.[this.selKey] ?? null
  }
  /** Product fitness of the selected plan with the current scales. */
  get selectedAptitud(): number | null {
    const F = this.selectedF
    if (!F || !this.apt) return this.detail?.aptitud ?? null
    if (this.selKey === 'rule') return aptitud(F, this.scenario?.rule?.feasible ? 0 : 1, this.apt)
    const i = this.selectedIndex
    return i === null || !this.gen ? null : aptitud(F, this.gen.violation[i], this.apt)
  }

  setApt(p: AptParams): void {
    this.apt = p
    if (this.selKey === 'aptitud') void this.refreshDetail()
  }
  get grid(): PlanGrid {
    if (this.selKey === 'empty' || !this.detail) return emptyGrid(this.S, this.M)
    return gridFromDetail(this.detail, this.S, this.M)
  }

  async init(): Promise<void> {
    try {
      this.runs = await api.runs()
      if (!this.runs.length) throw new Error('No hay corridas guardadas. Corre `make demo`.')
      const preferred = this.runs.find((r) => r.id === 'base_6x4_s1') ?? this.runs[0]
      await this.loadRun(preferred.id)
    } catch (e) {
      this.error = (e as Error).message
    } finally {
      this.loading = false
    }
  }

  async loadRun(id: string): Promise<void> {
    this.stopLive()
    this.playing = false
    const doc = await api.run(id)
    const sc = await api.scenario(doc.meta.scenario.name).catch(() => doc.meta.scenario)
    this.runId = id
    this.scenario = { ...doc.meta.scenario, rule: sc.rule }
    this.aptDefault = doc.meta.aptitud ?? sc.aptitud ?? null
    this.apt = this.aptDefault
    this.gens = doc.generations
    this.totalGens = doc.meta.generations
    this.cache.clear()
    this.down = []
    this.baseline = null
    api.baseline(id).then((b) => (this.baseline = b)).catch(() => (this.baseline = null))
    this.setGen(this.mode === 'guide' ? 0 : this.lastGen)
  }

  setGen(g: number): void {
    this.g = Math.max(0, Math.min(this.lastGen, g))
    if (this.selKey === 'click') this.selKey = 'balanced'
    void this.refreshDetail()
  }

  select(key: SelKey, idx: number | null = null): void {
    this.selKey = key
    this.selIdx = idx
    void this.refreshDetail()
  }

  async refreshDetail(): Promise<void> {
    const ticket = ++this.request
    this.detailNote = ''
    if (this.selKey === 'empty') return
    if (this.selKey === 'rule') {
      this.detail = this.scenario?.rule?.detail ?? null
      return
    }
    const i = this.selectedIndex
    if (i === null) {
      this.detailNote =
        this.selKey === 'aptitud' && this.gen?.stats.picks && !this.apt
          ? 'Esta corrida no trae la aptitud: vuelve a generarla con make demo.'
          : 'Aún no hay planes válidos en esta generación.'
      return
    }
    const key = `${this.g}:${i}`
    let d = this.cache.get(key)
    try {
      if (!d) {
        if (this.live) {
          if (this.g !== this.lastGen) {
            this.detailNote = 'En vivo solo se puede abrir un plan de la generación actual.'
            return
          }
          d = await this.client!.plan(i)
        } else d = await api.plan(this.runId!, this.g, i)
        this.cache.set(key, d)
      }
      if (ticket === this.request) this.detail = d
    } catch (e) {
      if (ticket === this.request) this.detailNote = (e as Error).message
    }
  }

  toggleDown(j: number): void {
    this.down = this.down.includes(j) ? this.down.filter((x) => x !== j) : [...this.down, j]
  }

  // ------------------------------------------------------------------ live mode
  startLive(scenario: string, config: Record<string, number>): void {
    this.stopLive()
    this.playing = false
    this.live = true
    this.liveRunning = true
    this.runId = null
    this.gens = []
    this.baseline = null
    this.cache.clear()
    this.client = new LiveClient(
      (e) => {
        if (e.type === 'started') {
          this.scenario = e.scenario
          this.aptDefault = e.aptitud ?? null
          this.apt = this.aptDefault
          api.scenario(e.scenario.name).then((s) => (this.scenario = { ...e.scenario, rule: s.rule }))
          this.totalGens = Number(e.config.generations)
        } else if (e.type === 'generation') {
          const { type: _t, ...rec } = e
          this.gens = [...this.gens, rec as GenRecord]
          this.g = this.lastGen
          void this.refreshDetail()
        } else if (e.type === 'finished' || e.type === 'stopped') {
          this.liveRunning = false
        } else if (e.type === 'error') {
          this.error = e.message
          this.liveRunning = false
        }
      },
      () => this.client?.send({ action: 'start', scenario, config }),
    )
  }

  liveControl(action: 'pause' | 'resume' | 'step' | 'stop'): void {
    this.client?.send({ action })
  }

  stopLive(): void {
    this.client?.close()
    this.client = null
    this.live = false
    this.liveRunning = false
  }
}

export const app = new AppState()
