<script lang="ts">
  import { onMount } from 'svelte'
  import { nines, niceTicks, staircase } from '../lib/format'
  import { app } from '../lib/state.svelte'
  import type { Objectives } from '../lib/types'

  let { showBaselines }: { showBaselines: boolean } = $props()
  let canvas: HTMLCanvasElement
  let W = 0
  let H = 0
  let points: { x: number; y: number; k: number }[] = []
  let axes: { c0: number; c1: number; y0: number; y1: number } | null = null
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches

  const yv = (f: Objectives) => (app.yAxis === 'lat' ? f[1] : nines(f[2]))
  const randomFront = $derived.by(() => {
    const b = app.baseline
    if (!b) return [] as Objectives[]
    let best = b.fronts[0]
    for (const f of b.fronts) if (f.gen <= app.g) best = f
    return best?.F ?? []
  })

  function targetAxes() {
    const gen = app.gen!
    const feas = gen.F.filter((_, k) => gen.violation[k] <= 0)
    const src = feas.length > 4 ? feas : app.gens[app.lastGen].F
    const cs = src.map((f) => f[0]).sort((a, b) => a - b)
    const ys = src.map(yv).sort((a, b) => a - b)
    const rule = app.scenario?.rule?.F
    let c0 = cs[0], c1 = cs[Math.floor(cs.length * 0.95)]
    let y0: number, y1: number
    if (app.yAxis === 'lat') {
      y0 = ys[0]
      y1 = ys[Math.floor(ys.length * 0.9)]
    } else {
      y0 = 0
      y1 = ys[ys.length - 1] + 0.3
    }
    if (rule) {
      c0 = Math.min(c0, rule[0]); c1 = Math.max(c1, rule[0])
      y0 = Math.min(y0, yv(rule)); y1 = Math.max(y1, yv(rule))
    }
    const pc = (c1 - c0) * 0.08 + 0.5
    const py = (y1 - y0) * 0.1 + 1e-3
    return { c0: Math.max(0, c0 - pc), c1: c1 + pc, y0: Math.max(0, y0 - py), y1: y1 + py }
  }

  function draw(): void {
    const ctx = canvas?.getContext('2d')
    const gen = app.gen
    if (!ctx || !W || !gen) return
    const t = targetAxes()
    if (!axes || reduce) axes = t
    else for (const k of ['c0', 'c1', 'y0', 'y1'] as const) axes[k] += (t[k] - axes[k]) * 0.12
    const A = axes
    const R = { x0: 52, y0: 16, x1: W - 14, y1: H - 36 }
    const P = (f: Objectives): [number, number] => [
      R.x0 + ((f[0] - A.c0) / (A.c1 - A.c0)) * (R.x1 - R.x0),
      R.y1 - ((yv(f) - A.y0) / (A.y1 - A.y0)) * (R.y1 - R.y0),
    ]
    ctx.fillStyle = '#fff'
    ctx.fillRect(0, 0, W, H)
    ctx.font = '12.5px Inter, sans-serif'
    ctx.strokeStyle = '#eef1f4'
    ctx.fillStyle = '#5d6875'
    ctx.lineWidth = 1
    for (const v of niceTicks(A.y0, A.y1, 5)) {
      const y = R.y1 - ((v - A.y0) / (A.y1 - A.y0)) * (R.y1 - R.y0)
      ctx.beginPath(); ctx.moveTo(R.x0, y); ctx.lineTo(R.x1, y); ctx.stroke()
      ctx.textAlign = 'right'
      ctx.fillText(app.yAxis === 'lat' ? String(Math.round(v)) : v.toFixed(1), R.x0 - 6, y + 4)
    }
    for (const v of niceTicks(A.c0, A.c1, W < 480 ? 4 : 7)) {
      const x = R.x0 + ((v - A.c0) / (A.c1 - A.c0)) * (R.x1 - R.x0)
      ctx.beginPath(); ctx.moveTo(x, R.y0); ctx.lineTo(x, R.y1); ctx.stroke()
      ctx.textAlign = 'center'
      ctx.fillText(v < 10 ? v.toFixed(1) : String(Math.round(v)), x, R.y1 + 16)
    }
    ctx.textAlign = 'right'
    ctx.fillText('costo →', R.x1, H - 5)
    ctx.textAlign = 'left'
    ctx.fillText(app.yAxis === 'lat' ? 'latencia, ms (abajo es mejor)' : 'disponibilidad, nueves (arriba es mejor)', R.x0 + 6, R.y0 + 12)
    ctx.save()
    ctx.beginPath(); ctx.rect(R.x0, R.y0, R.x1 - R.x0, R.y1 - R.y0); ctx.clip()
    const maximize = app.yAxis !== 'lat'
    if (showBaselines) {
      const rf = staircase(randomFront, (f) => f[0], yv, maximize)
      ctx.strokeStyle = '#7a8794'
      ctx.setLineDash([4, 4])
      ctx.beginPath()
      rf.forEach((f, k) => { const [x, y] = P(f); if (k) ctx.lineTo(x, y); else ctx.moveTo(x, y) })
      ctx.stroke()
      ctx.setLineDash([])
      for (const f of rf) { const [x, y] = P(f); ctx.strokeRect(x - 3, y - 3, 6, 6) }
      const rule = app.scenario?.rule?.F
      if (rule) {
        const [rx, ry] = P(rule)
        ctx.save(); ctx.translate(rx, ry); ctx.rotate(Math.PI / 4); ctx.fillStyle = '#1f2833'; ctx.fillRect(-5, -5, 10, 10); ctx.restore()
        ctx.fillStyle = '#1f2833'; ctx.font = '600 12.5px Inter, sans-serif'
        const right = rx > R.x1 - 100
        ctx.textAlign = right ? 'right' : 'left'
        ctx.fillText('regla simple', rx + (right ? -10 : 10), ry - 8)
      }
    }
    const isFront = (k: number) => gen.rank[k] === 0 && gen.violation[k] <= 0
    const front = staircase(gen.F.filter((_, k) => isFront(k)), (f) => f[0], yv, maximize)
    if (front.length > 1) {
      ctx.beginPath()
      front.forEach((f, k) => { const [x, y] = P(f); if (k) ctx.lineTo(x, y); else ctx.moveTo(x, y) })
      ctx.strokeStyle = '#2b3542'; ctx.lineWidth = 2; ctx.stroke()
    }
    points = []
    gen.F.forEach((f, k) => {
      const [x, y] = P(f)
      points.push({ x, y, k })
      ctx.fillStyle = isFront(k) ? '#f5a524' : gen.violation[k] <= 0 ? '#b7c0cb' : '#e7b9b9'
      ctx.beginPath(); ctx.arc(x, y, isFront(k) ? 5.5 : 3.6, 0, 7); ctx.fill()
    })
    const sel = app.selectedF
    if (sel && app.selKey !== 'rule') {
      const [x, y] = P(sel)
      ctx.strokeStyle = '#2b3542'; ctx.lineWidth = 2
      ctx.beginPath(); ctx.arc(x, y, 10, 0, 7); ctx.stroke()
    }
    ctx.restore()
  }

  onMount(() => {
    const ro = new ResizeObserver(() => {
      const dpr = Math.min(2, devicePixelRatio || 1)
      W = canvas.clientWidth
      H = canvas.clientHeight
      canvas.width = Math.round(W * dpr)
      canvas.height = Math.round(H * dpr)
      canvas.getContext('2d')!.setTransform(dpr, 0, 0, dpr, 0, 0)
    })
    ro.observe(canvas)
    let raf = 0
    const loop = () => { draw(); raf = requestAnimationFrame(loop) }
    raf = requestAnimationFrame(loop)
    return () => { ro.disconnect(); cancelAnimationFrame(raf) }
  })

  function click(e: MouseEvent): void {
    const r = canvas.getBoundingClientRect()
    const x = e.clientX - r.left
    const y = e.clientY - r.top
    let best: number | null = null
    let bd = 22 * 22
    for (const p of points) {
      const d = (p.x - x) ** 2 + (p.y - y) ** 2
      if (d < bd) { bd = d; best = p.k }
    }
    if (best !== null) app.select('click', best)
  }
</script>

<section class="pane">
  <div class="ph">
    <h3>Frente de Pareto</h3>
    <div class="seg" role="group" aria-label="Eje vertical">
      <button type="button" class:on={app.yAxis === 'lat'} onclick={() => { app.yAxis = 'lat'; axes = null }}>Latencia</button>
      <button type="button" class:on={app.yAxis === 'av'} onclick={() => { app.yAxis = 'av'; axes = null }}>Disponibilidad</button>
    </div>
  </div>
  <div class="cv">
    <canvas bind:this={canvas} onclick={click} aria-label="Población y frente; clic en un punto para verlo en el clúster"></canvas>
  </div>
  <div class="foot">
    <span title="No dominado en los tres objetivos; la línea une los que no se superan en este plano"><i style="background:var(--acc)"></i>Frente del AG (3 objetivos; la línea, en este plano)</span>
    <span><i style="background:#b7c0cb"></i>Resto de la población</span>
    <span><i style="background:#e7b9b9"></i>Inválido</span>
    {#if showBaselines}<span><i class="sq"></i>Frente aleatorio · ◆ regla simple</span>{/if}
  </div>
</section>

<style>
  canvas { cursor: crosshair; }
  .foot { display: flex; flex-wrap: wrap; gap: 4px 14px; font-size: 13px; color: var(--mute); padding: 6px 14px 10px; }
  .foot span { display: inline-flex; align-items: center; gap: 6px; }
  .foot i { display: inline-block; width: 10px; height: 10px; border-radius: 50%; }
  .foot i.sq { background: transparent; border: 2px solid #7a8794; border-radius: 2px; }
</style>
