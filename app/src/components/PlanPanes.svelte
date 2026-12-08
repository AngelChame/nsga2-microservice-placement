<script lang="ts">
  // Plan strip, scenario chips, genome and score explanation: the small panes of the stage.
  import { formulaText } from '../lib/aptitud'
  import { SERVICE_COLORS } from '../lib/cluster'
  import AptControls from './AptControls.svelte'
  import { fmtAvailability, fmtNum, nines } from '../lib/format'
  import { app, PICKS } from '../lib/state.svelte'
  import type { PaneId } from '../lib/story'

  let { pane }: { pane: PaneId } = $props()

  const color = (i: number) => SERVICE_COLORS[i % SERVICE_COLORS.length]
  const F = $derived(app.selectedF)
  const grid = $derived(app.grid)
  const replicas = $derived(grid.exist.flat().filter(Boolean).length)
  const totalCpu = $derived(grid.cpu.flat().reduce((a, b) => a + b, 0))
  const source = $derived.by(() => {
    const name = PICKS.find((p) => p[0] === app.selKey)?.[1]
    if (app.selKey === 'empty') return 'Clúster vacío: todavía no hay plan.'
    if (app.selKey === 'rule') return 'Regla simple (línea base fija).'
    if (app.selKey === 'click') return `Plan elegido en la gráfica · generación ${app.g}.`
    return `${name} del frente · generación ${app.g}.`
  })
  const genes = $derived(app.detail?.genes ?? [])
  const S = $derived(app.S)
  const M = $derived(app.M)
</script>

{#if pane === 'plan'}
  <section class="pane">
    <div class="strip">
      <p class="src">{source} {app.detailNote}</p>
      <div class="kpi"><span>Costo</span><b>{F ? fmtNum(F[0], 2) : '–'}</b><em>por hora</em></div>
      <div class="kpi"><span>Latencia</span><b>{F ? `${fmtNum(F[1], 1)} ms` : '–'}</b><em>promedio</em></div>
      <div class="kpi"><span>Disponibilidad</span><b>{F ? fmtAvailability(F[2]) : '–'}</b><em>{F ? `${fmtNum(nines(F[2]), 1)} nueves` : ''}</em></div>
      <div class="kpi"><span>Aptitud</span><b>{app.selectedAptitud != null ? fmtNum(app.selectedAptitud, 3) : '–'}</b><em>producto · más es mejor</em></div>
      <div class="kpi"><span>Réplicas</span><b>{replicas}</b><em>{fmtNum(totalCpu, 1)} CPU en total</em></div>
      <div class="picks">
        {#each PICKS as [key, label] (key)}
          <button type="button" class="pick" class:on={app.selKey === key} onclick={() => app.select(key)}>{label}</button>
        {/each}
      </div>
    </div>
    <AptControls />
  </section>
{:else if pane === 'services' && app.scenario}
  <section class="pane">
    <div class="ph"><h3>Lo que hay que repartir</h3><span>datos fijos del escenario (de simulación)</span></div>
    <div class="chips">
      {#each app.scenario.services as s, i (s.name)}
        <span class="chip"><i style:background={color(i)}></i>{s.name} · {s.k} req/s por CPU · {s.v} visitas</span>
      {/each}
      {#each app.scenario.servers as s (s.name)}
        <span class="chip"><i style:background="#2b3542"></i>{s.name} · {s.price} por CPU · {fmtNum(s.availability * 100, 1)} % · {s.capacity} CPU</span>
      {/each}
    </div>
  </section>
{:else if pane === 'genome' && app.scenario}
  <section class="pane">
    <div class="ph"><h3>Los {3 * S * M} genes del plan</h3><span>valor del gen (intensidad) y lo que significa</span></div>
    <div class="gscroll">
      <div class="genome" style:grid-template-columns={`86px repeat(${S * M}, minmax(22px, 1fr))`}>
        <span></span>
        {#each Array(S * M) as _, k (k)}
          <span class="h">{k % M === 0 ? app.scenario.services[Math.floor(k / M)].name.slice(0, 4) : ''}</span>
        {/each}
        {#each ['Presencia', 'CPU', 'Tráfico'] as label, r (label)}
          <span class="lab">{label}</span>
          {#each Array(S * M) as _, k (k)}
            {@const i = Math.floor(k / M)}
            {@const j = k % M}
            {@const gene = genes[r * S * M + k] ?? 0}
            {@const on = grid.exist[i]?.[j]}
            <span
              class="c"
              title={`${app.scenario.services[i].name} en ${app.scenario.servers[j].name}: gen ${gene.toFixed(3)}`}
              style:background={r === 0 ? (on ? color(i) : '#dfe4ea') : on ? (r === 1 ? '#2b3542' : '#c77d00') : '#eef1f4'}
              style:opacity={r === 0 || !on ? 1 : 0.3 + 0.7 * gene}
            >
              {#if on}{r === 0 ? 'sí' : r === 1 ? grid.cpu[i][j].toFixed(1) : `${Math.round(grid.share[i][j] * 100)}%`}{/if}
            </span>
          {/each}
        {/each}
      </div>
    </div>
  </section>
{:else if pane === 'score'}
  <section class="pane">
    <div class="ph"><h3>Cómo se califica el plan</h3><span>tres objetivos que chocan</span></div>
    <div class="explain">
      {#if F && app.scenario}
        <div><span>Costo</span><b>{fmtNum(F[0], 2)}</b><p>Precio por CPU de cada servidor, más {app.scenario.params.fixed_cost} fijo por réplica.</p></div>
        <div><span>Latencia</span><b>{fmtNum(F[1], 1)} ms</b><p>Espera en la cola de cada réplica, ponderada por visitas, más {app.scenario.params.network_latency_ms} ms cuando el frontend llama a otro servidor.</p></div>
        <div><span>Disponibilidad</span><b>{fmtAvailability(F[2])}</b><p>Suma de los {2 ** M} estados de los servidores (arriba o caído) en que todos los servicios conservan una réplica viva.</p></div>
        <div><span>Aptitud (producto)</span><b>{app.selectedAptitud != null ? fmtNum(app.selectedAptitud, 3) : '–'}</b><p>{app.apt ? formulaText(app.apt) : 'nueves × 1/(1 + costo/costo máx.) × 1/(1 + latencia/1000 ms)'}. Vale 0 si el plan rompe una restricción. Solo se reporta: el NSGA-II no la usa para elegir.</p></div>
      {:else}
        <p>Elige un plan para ver sus calificaciones.</p>
      {/if}
    </div>
  </section>
{/if}

<style>
  .strip { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)) minmax(0, 1.6fr); gap: 12px; padding: 12px 14px; align-items: center; }
  @media (max-width: 820px) { .strip { grid-template-columns: repeat(2, minmax(0, 1fr)); } .picks { grid-column: 1 / -1; } }
  .src { grid-column: 1 / -1; margin: -4px 0 0; font-size: 13px; color: var(--mute); }
  .kpi span { display: block; font-size: 13px; color: var(--mute); }
  .kpi b { font-size: clamp(18px, 2.2vw, 23px); font-variant-numeric: tabular-nums; white-space: nowrap; }
  .kpi em { display: block; font-style: normal; font-size: 12.5px; color: var(--mute); }
  .picks { display: flex; flex-wrap: wrap; gap: 6px; }
  .pick { border: 1px solid var(--line); background: #fff; border-radius: 8px; min-height: 40px; padding: 0 10px; font-weight: 600; font-size: 14px; }
  .pick.on { border-color: var(--acc); background: var(--accs); }
  .chips { display: flex; flex-wrap: wrap; gap: 6px; padding: 4px 14px 14px; }
  .chip { display: inline-flex; align-items: center; gap: 6px; border: 1px solid var(--line); border-radius: 999px; padding: 4px 10px; font-size: 13.5px; white-space: nowrap; }
  .chip i { width: 10px; height: 10px; border-radius: 2px; }
  .gscroll { overflow-x: auto; padding: 4px 14px 14px; }
  .genome { display: grid; gap: 2px; font-size: 12px; align-items: center; min-width: 720px; }
  .lab { font-weight: 600; color: var(--mute); }
  .c { height: 26px; border-radius: 3px; display: grid; place-items: center; font-size: 11px; font-variant-numeric: tabular-nums; color: #fff; overflow: hidden; }
  .h { font-size: 11px; color: var(--mute); }
  .explain { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; padding: 4px 14px 14px; }
  @media (max-width: 760px) { .explain { grid-template-columns: minmax(0, 1fr); } }
  .explain div { border-top: 2px solid var(--slate); padding-top: 8px; }
  .explain b { font-size: 20px; font-variant-numeric: tabular-nums; }
  .explain p { margin: 4px 0 0; font-size: 13.5px; color: var(--mute); }
</style>
