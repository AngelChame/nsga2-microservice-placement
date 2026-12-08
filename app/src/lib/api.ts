import type { AptParams } from './aptitud'
import type { Baseline, GenRecord, PlanDetail, RunDoc, RunSummary, ScenarioDoc } from './types'

async function getJson<T>(url: string): Promise<T> {
  const r = await fetch(url)
  if (!r.ok) {
    let msg = `${r.status}`
    try {
      msg = (await r.json()).detail ?? msg
    } catch {
      /* keep the status code */
    }
    throw new Error(msg)
  }
  return (await r.json()) as T
}

export const api = {
  runs: () => getJson<RunSummary[]>('/api/runs'),
  run: (id: string) => getJson<RunDoc>(`/api/runs/${encodeURIComponent(id)}`),
  baseline: (id: string) => getJson<Baseline>(`/api/runs/${encodeURIComponent(id)}/baseline`),
  plan: (id: string, gen: number, index: number) =>
    getJson<PlanDetail>(`/api/runs/${encodeURIComponent(id)}/plan?gen=${gen}&index=${index}`),
  scenarios: () => getJson<{ name: string; services: number; servers: number; genes: number }[]>('/api/scenarios'),
  scenario: (name: string) => getJson<ScenarioDoc>(`/api/scenarios/${encodeURIComponent(name)}`),
}

type LiveEvent =
  | { type: 'started'; scenario: ScenarioDoc; config: Record<string, unknown>; aptitud?: AptParams }
  | ({ type: 'generation' } & GenRecord)
  | ({ type: 'plan' } & PlanDetail)
  | { type: 'finished' | 'stopped' }
  | { type: 'error'; message: string }

/** Live mode: one WebSocket run driven by the server (D21). */
export class LiveClient {
  private ws: WebSocket
  private pendingPlan: ((p: PlanDetail) => void) | null = null

  constructor(
    private onEvent: (e: LiveEvent) => void,
    onOpen: () => void,
  ) {
    const proto = location.protocol === 'https:' ? 'wss' : 'ws'
    this.ws = new WebSocket(`${proto}://${location.host}/ws/live`)
    this.ws.onopen = onOpen
    this.ws.onmessage = (m) => {
      const e = JSON.parse(m.data) as LiveEvent
      if (e.type === 'plan' && this.pendingPlan) {
        this.pendingPlan(e)
        this.pendingPlan = null
      } else this.onEvent(e)
    }
    this.ws.onclose = () => this.onEvent({ type: 'stopped' })
  }

  send(msg: Record<string, unknown>): void {
    if (this.ws.readyState === WebSocket.OPEN) this.ws.send(JSON.stringify(msg))
  }

  plan(index: number): Promise<PlanDetail> {
    return new Promise((resolve) => {
      this.pendingPlan = resolve
      this.send({ action: 'plan', index })
    })
  }

  close(): void {
    this.ws.close()
  }
}
