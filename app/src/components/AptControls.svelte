<script lang="ts">
  // Scales of the product fitness. Changing them re-scores the plans already evaluated:
  // the front and NSGA-II do not change, only which plan has the "Mejor aptitud".
  import { formulaText, sameParams, type AptMode } from '../lib/aptitud'
  import { fmtAvailability, fmtNum, nines } from '../lib/format'
  import { app, PICKS } from '../lib/state.svelte'

  const p = $derived(app.apt)
  const changed = $derived(!!p && !sameParams(p, app.aptDefault))
  const top = $derived(app.aptGens[app.g]?.top ?? null)
  const winner = $derived.by(() => {
    if (top === null || !app.gen) return null
    const f = app.gen.F[top]
    const picks = app.gen.stats.picks
    const same = picks
      ? PICKS.filter(([k]) => k !== 'aptitud' && k !== 'rule' && picks[k as keyof typeof picks] === top).map(([, l]) => l)
      : []
    return { f, same }
  })

  function setNum(key: 'cost_ref' | 'latency_ref', e: Event): void {
    const v = Number((e.currentTarget as HTMLInputElement).value)
    if (p && Number.isFinite(v) && v > 0) app.setApt({ ...p, [key]: v })
  }
  function setMode(m: AptMode): void {
    if (p) app.setApt({ ...p, availability: m })
  }
</script>

{#if p}
  <details class="apt">
    <summary>
      <b>Ajustar la aptitud</b>
      <span>{formulaText(p)}{changed ? ' · cambiada' : ''}</span>
    </summary>
    <div class="row">
      <label>Costo de referencia
        <input type="number" min="0.1" step="0.1" value={p.cost_ref} onchange={(e) => setNum('cost_ref', e)} />
      </label>
      <label>Latencia de referencia (ms)
        <input type="number" min="1" step="10" value={p.latency_ref} onchange={(e) => setNum('latency_ref', e)} />
      </label>
      <div class="mode">
        <span>Disponibilidad</span>
        <div class="seg" role="group" aria-label="Disponibilidad en la aptitud">
          <button type="button" class:on={p.availability === 'nueves'} onclick={() => setMode('nueves')}>Nueves</button>
          <button type="button" class:on={p.availability === 'porcentaje'} onclick={() => setMode('porcentaje')}>Porcentaje</button>
        </div>
      </div>
      <button type="button" class="reset" disabled={!changed} onclick={() => app.aptDefault && app.setApt(app.aptDefault)}>Restablecer</button>
    </div>
    <p class="win">
      {#if winner}
        Mejor aptitud en la generación {app.g}: costo <b>{fmtNum(winner.f[0], 2)}</b> · <b>{fmtNum(winner.f[1], 1)} ms</b> ·
        <b>{fmtAvailability(winner.f[2])}</b> ({fmtNum(nines(winner.f[2]), 1)} nueves){winner.same.length ? ` · es el mismo plan que ${winner.same.join(' y ')}` : ''}.
      {:else}
        Aún no hay planes válidos en esta generación.
      {/if}
      Solo cambia esta calificación: el frente y el NSGA-II son los mismos.
    </p>
  </details>
{/if}

<style>
  .apt { border-top: 1px solid var(--line); padding: 8px 14px 10px; font-size: 13.5px; }
  summary { cursor: pointer; display: flex; flex-wrap: wrap; gap: 4px 12px; align-items: baseline; }
  summary span { color: var(--mute); font-variant-numeric: tabular-nums; }
  .row { display: flex; flex-wrap: wrap; gap: 10px 16px; align-items: end; margin-top: 8px; }
  label { display: grid; gap: 3px; color: var(--mute); }
  input { width: 120px; min-height: 36px; border: 1px solid var(--line); border-radius: 8px; padding: 0 8px; font: inherit; color: inherit; }
  .mode { display: grid; gap: 3px; color: var(--mute); }
  .reset { border: 1px solid var(--line); background: #fff; border-radius: 8px; min-height: 38px; padding: 0 10px; font-weight: 600; }
  .reset:disabled { opacity: 0.5; }
  .win { margin: 8px 0 0; color: var(--mute); }
  .win b { color: var(--ink); font-variant-numeric: tabular-nums; }
</style>
