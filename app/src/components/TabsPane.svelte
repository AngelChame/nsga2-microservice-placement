<script lang="ts">
  import { line as d3line } from 'd3-shape'
  import { scaleLinear } from 'd3-scale'
  import { SERVICE_COLORS } from '../lib/cluster'
  import { coverage, fmtAvailability, fmtNum, nines, niceTicks } from '../lib/format'
  import { app, type Tab } from '../lib/state.svelte'
  import type { Objectives } from '../lib/types'

  let { showTabs }: { showTabs: boolean } = $props()

  const TABS: [Tab, string][] = [
    ['conv', 'Convergencia'],
    ['cmp', 'Comparación'],
    ['dep', 'Despliegue'],
    ['scn', 'Escenario'],
  ]

  // ------------------------------------------------------------- convergence
  type Series = { key: string; values: (number | null)[]; color: string; width: number }
  const charts = $derived.by(() => {
    const gens = app.gens
    const val = (k: number, which: 'best' | 'mean') =>
      gens.map((g) => {
        const v = g.stats[which][k]
        return v === null || v === undefined ? null : k === 2 ? nines(v) : v
      })
    return [
      { title: 'Costo', note: 'mejor y promedio · menos es mejor', series: [
        { key: 'm', values: val(0, 'mean'), color: '#c9d0d8', width: 1.5 },
        { key: 'b', values: val(0, 'best'), color: '#2b3542', width: 2.5 }] },
      { title: 'Latencia, ms', note: 'mejor y promedio · menos es mejor', series: [
        { key: 'm', values: val(1, 'mean'), color: '#c9d0d8', width: 1.5 },
        { key: 'b', values: val(1, 'best'), color: '#2b3542', width: 2.5 }] },
      { title: 'Disponibilidad, en nueves', note: 'mejor y promedio · más es mejor', series: [
        { key: 'm', values: val(2, 'mean'), color: '#c9d0d8', width: 1.5 },
        { key: 'b', values: gens.map((g) => (g.stats.best[2] == null ? null : nines(g.stats.best[2]))), color: '#2b3542', width: 2.5 }] },
      { title: 'Aptitud (producto)', note: 'mejor y promedio · más es mejor', series: [
        { key: 'm', values: gens.map((g, i) => (app.apt ? app.aptGens[i]?.mean : g.stats.aptitud_mean) ?? null), color: '#c9d0d8', width: 1.5 },
        { key: 'b', values: gens.map((g, i) => (app.apt ? app.aptGens[i]?.best : g.stats.aptitud_best) ?? null), color: '#f5a524', width: 2.5 }] },
      { title: 'Hipervolumen 3D', note: 'naranja AG · gris aleatoria', series: [
        { key: 'r', values: app.baseline ? app.baseline.hv3d.slice(0, gens.length) : [], color: '#9aa5b1', width: 2 },
        { key: 'g', values: gens.map((g) => g.stats.hv3d ?? null), color: '#f5a524', width: 2.5 }] },
    ] as { title: string; note: string; series: Series[] }[]
  })
  let widths = $state<number[]>([300, 300, 300, 300, 300])
  const H = 130
  function path(s: Series, W: number, lo: number, hi: number): string {
    const n = Math.max(1, app.totalGens)
    const x = scaleLinear().domain([0, n]).range([40, W - 8])
    const y = scaleLinear().domain([lo, hi]).range([H - 20, 8])
    const gen = d3line<number | null>()
      .defined((v, i) => v !== null && Number.isFinite(v) && i <= app.g)
      .x((_, i) => x(i))
      .y((v) => y(v as number))
    return gen(s.values) ?? ''
  }
  function range(series: Series[]): [number, number] {
    const vals = series.flatMap((s) => s.values.filter((v): v is number => v !== null && Number.isFinite(v)))
    if (!vals.length) return [0, 1]
    let lo = Math.min(...vals)
    let hi = Math.max(...vals)
    if (hi - lo < 1e-9) { hi += 1; lo -= 1 }
    const pad = (hi - lo) * 0.08
    return [lo - pad, hi + pad]
  }

  // -------------------------------------------------------------- comparison
  const cmp = $derived.by(() => {
    const gen = app.gen
    if (!gen) return null
    const N = gen.F.filter((_, k) => gen.rank[k] === 0 && gen.violation[k] <= 0)
    let R: Objectives[] = []
    if (app.baseline) for (const f of app.baseline.fronts) if (f.gen <= app.g) R = f.F
    const rule = app.scenario?.rule?.F
    if (!N.length) return null
    const best = (F: Objectives[], k: number) => (F.length ? Math.min(...F.map((f) => f[k])) : NaN)
    const hvR = app.baseline?.hv3d[app.g]
    return {
      ga: N, R, rule,
      rows: [
        ['Hipervolumen 3D', gen.stats.hv3d ?? NaN, hvR ?? NaN, NaN, 'max', (v: number) => v.toFixed(3)],
        ['Mejor costo', best(N, 0), best(R, 0), rule?.[0] ?? NaN, 'min', (v: number) => fmtNum(v, 2)],
        ['Mejor latencia, ms', best(N, 1), best(R, 1), rule?.[1] ?? NaN, 'min', (v: number) => fmtNum(v, 1)],
        ['Mejor disponibilidad', best(N, 2), best(R, 2), rule?.[2] ?? NaN, 'min', (v: number) => fmtAvailability(v)],
        ['Planes no dominados', N.length, R.length, 1, 'none', (v: number) => String(v)],
      ] as [string, number, number, number, string, (v: number) => string][],
      gaCoversR: coverage(N, R),
      rCoversGa: coverage(R, N),
    }
  })
  const winner = (vals: number[], best: string) => {
    const ok = vals.filter(Number.isFinite)
    return best === 'max' ? Math.max(...ok) : best === 'min' ? Math.min(...ok) : NaN
  }
</script>

<section class="pane">
  {#if showTabs}
    <div class="tabs" role="tablist">
      {#each TABS as [id, label] (id)}
        <button type="button" role="tab" aria-selected={app.tab === id} class:on={app.tab === id} onclick={() => (app.tab = id)}>{label}</button>
      {/each}
    </div>
  {/if}
  <div class="tab">
    {#if app.tab === 'conv'}
      <div class="mini">
        {#each charts as c, i (c.title)}
          {@const [lo, hi] = range(c.series)}
          {@const W = widths[i]}
          {@const y = scaleLinear().domain([lo, hi]).range([H - 20, 8])}
          {@const xg = scaleLinear().domain([0, Math.max(1, app.totalGens)]).range([40, W - 8])}
          <div class="mc" bind:clientWidth={widths[i]}>
            <b>{c.title}</b><span>{c.note}</span>
            <svg viewBox={`0 0 ${W} ${H}`} aria-label={c.title}>
              {#each niceTicks(lo, hi, 3) as t (t)}
                <line x1="40" x2={W - 8} y1={y(t)} y2={y(t)} stroke="#eef1f4" />
                <text x="35" y={y(t) + 4} text-anchor="end">{Math.abs(t) < 10 ? t.toFixed(1) : t.toFixed(0)}</text>
              {/each}
              <text x="40" y={H - 4}>0</text>
              <text x={W - 8} y={H - 4} text-anchor="end">gen {app.totalGens}</text>
              {#each c.series as s (s.key)}
                <path d={path(s, W, lo, hi)} fill="none" stroke={s.color} stroke-width={s.width} stroke-linejoin="round" />
              {/each}
              <line x1={xg(app.g)} x2={xg(app.g)} y1="8" y2={H - 20} stroke="#f5a524" stroke-dasharray="3 3" />
            </svg>
          </div>
        {/each}
      </div>
    {:else if app.tab === 'cmp'}
      {#if cmp}
        <p class="lead">
          Con las mismas {((app.g + 1) * Number(app.gens[0]?.F.length ?? 0)).toLocaleString('es-MX')} evaluaciones y el mismo muestreo inicial,
          el frente actual del NSGA-II cubre el {Math.round(cmp.gaCoversR * 100)} % de los planes de la búsqueda aleatoria,
          y la aleatoria cubre el {Math.round(cmp.rCoversGa * 100)} % del frente del AG. La regla simple da un solo plan.
          {#if !app.baseline}<span class="note">(Calculando la búsqueda aleatoria…)</span>{/if}
        </p>
        <div class="scroll">
          <table>
            <thead><tr><th>Medida</th><th>NSGA-II</th><th>Aleatoria</th><th>Regla simple</th></tr></thead>
            <tbody>
              {#each cmp.rows as [name, a, b, c, best, f] (name)}
                {@const w = winner([a, b, c], best)}
                <tr>
                  <td>{name}</td>
                  {#each [a, b, c] as v, k (k)}<td class:win={v === w}>{Number.isFinite(v) ? f(v) : '–'}</td>{/each}
                </tr>
              {/each}
            </tbody>
          </table>
        </div>
        <p class="note">El hipervolumen del NSGA-II es el de todo lo que encontró hasta esta generación (su archivo de no dominados).</p>
      {:else}
        <p class="lead">Todavía no hay planes válidos en el frente.</p>
      {/if}
    {:else if app.tab === 'dep' && app.scenario}
      <p class="lead">CPU asignada · porcentaje del tráfico del servicio que atiende cada réplica.</p>
      <div class="scroll">
        <table>
          <thead><tr><th>Servicio</th>{#each app.scenario.servers as s (s.name)}<th>{s.name} · {fmtNum(s.availability * 100, 1)} %</th>{/each}</tr></thead>
          <tbody>
            {#each app.scenario.services as s, i (s.name)}
              <tr>
                <td><i class="sw" style:background={SERVICE_COLORS[i % SERVICE_COLORS.length]}></i>{s.name}</td>
                {#each app.scenario.servers as _, j (j)}
                  {#if app.grid.exist[i][j]}
                    <td><span class="cpu" style:width={`${Math.round((app.grid.cpu[i][j] / 4) * 34)}px`}></span>{app.grid.cpu[i][j].toFixed(1)} · {Math.round(app.grid.share[i][j] * 100)} %</td>
                  {:else}<td class="off">·</td>{/if}
                {/each}
              </tr>
            {/each}
          </tbody>
        </table>
      </div>
    {:else if app.tab === 'scn' && app.scenario}
      {@const sc = app.scenario}
      <div class="two">
        <div class="scroll">
          <table>
            <thead><tr><th>Servicio</th><th>k, req/s por CPU</th><th>Visitas</th></tr></thead>
            <tbody>{#each sc.services as s, i (s.name)}<tr><td><i class="sw" style:background={SERVICE_COLORS[i % SERVICE_COLORS.length]}></i>{s.name}</td><td>{s.k}</td><td>{s.v}</td></tr>{/each}</tbody>
          </table>
        </div>
        <div class="scroll">
          <table>
            <thead><tr><th>Servidor</th><th>Precio por CPU</th><th>Disponibilidad</th><th>CPU</th></tr></thead>
            <tbody>{#each sc.servers as s (s.name)}<tr><td>{s.name}</td><td>{s.price}</td><td>{fmtNum(s.availability * 100, 1)} %</td><td>{s.capacity}</td></tr>{/each}</tbody>
          </table>
        </div>
      </div>
      <p class="lead" style="margin-top:12px">
        Solo decidir en qué servidores va cada servicio da (2^{sc.servers.length} − 1)^{sc.services.length} ≈
        {(Math.pow(2 ** sc.servers.length - 1, sc.services.length)).toExponential(1)} combinaciones; con CPU y tráfico continuos son infinitas.
        Tráfico {sc.params.traffic} req/s, red {sc.params.network_latency_ms} ms entre servidores distintos, {sc.params.fixed_cost} fijo por réplica. Valores de simulación.
      </p>
    {/if}
  </div>
</section>

<style>
  .tabs { display: flex; gap: 4px; padding: 8px 10px 0; border-bottom: 1px solid var(--line); overflow-x: auto; }
  .tabs button { border: 0; background: transparent; min-height: 42px; padding: 0 12px; font-weight: 600; color: var(--mute); border-bottom: 3px solid transparent; white-space: nowrap; }
  .tabs button.on { color: var(--ink); border-bottom-color: var(--acc); }
  .tab { padding: 12px 14px 14px; }
  .mini { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 12px; }
  @media (max-width: 900px) { .mini { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
  @media (max-width: 480px) { .mini { grid-template-columns: minmax(0, 1fr); } }
  .mc b { font-size: 13.5px; display: block; }
  .mc span { font-size: 12.5px; color: var(--mute); }
  .mc svg { display: block; width: 100%; height: 130px; }
  .mc text { font-size: 11px; fill: var(--mute); }
  .cpu { display: inline-block; height: 6px; background: var(--slate); border-radius: 2px; margin-right: 6px; vertical-align: 1px; }
  .two { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; }
  @media (max-width: 760px) { .two { grid-template-columns: minmax(0, 1fr); } }
</style>
