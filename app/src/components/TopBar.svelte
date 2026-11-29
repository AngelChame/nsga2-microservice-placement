<script lang="ts">
  import { api } from '../lib/api'
  import { app } from '../lib/state.svelte'

  let { onMode }: { onMode: (m: 'guide' | 'explore') => void } = $props()
  let scenarios = $state<{ name: string; genes: number }[]>([])
  let liveScenario = $state('base_6x4')
  let livePop = $state(100)
  let liveGens = $state(300)
  let liveSeed = $state(1)
  let showLive = $state(false)

  $effect(() => {
    if (showLive && !scenarios.length) api.scenarios().then((s) => (scenarios = s)).catch(() => {})
  })

  function startLive(): void {
    app.mode = 'explore'
    onMode('explore')
    app.startLive(liveScenario, { pop_size: livePop, generations: liveGens, seed: liveSeed })
  }
  const evaluations = $derived(app.gen?.evaluations ?? 0)
</script>

<header class="top">
  <div class="tin">
    <span class="brand"><i></i>MicroGen</span>
    <div class="seg" role="group" aria-label="Modo">
      <button type="button" class:on={app.mode === 'guide'} onclick={() => onMode('guide')}>Guiado</button>
      <button type="button" class:on={app.mode === 'explore'} onclick={() => onMode('explore')}>Explorar</button>
    </div>
    <label class="src">
      <span class="vh">Corrida</span>
      <select
        value={app.live ? '__live' : app.runId ?? ''}
        onchange={(e) => {
          const v = (e.target as HTMLSelectElement).value
          if (v === '__live') showLive = true
          else { showLive = false; app.loadRun(v) }
        }}
      >
        {#each app.runs as r (r.id)}
          <option value={r.id}>Repetición · {r.scenario} · semilla {r.seed}</option>
        {/each}
        <option value="__live">En vivo…</option>
      </select>
    </label>
    {#if app.live}
      <div class="tl">
        <button type="button" class="btn pri" disabled={!app.liveRunning} onclick={() => app.liveControl('pause')}>Pausa</button>
        <button type="button" class="btn" disabled={!app.liveRunning} onclick={() => app.liveControl('resume')}>Seguir</button>
        <button type="button" class="btn" disabled={!app.liveRunning} onclick={() => app.liveControl('step')}>Paso</button>
        <button type="button" class="btn" disabled={!app.liveRunning} onclick={() => app.liveControl('stop')}>Detener</button>
      </div>
    {:else}
      <div class="tl">
        <button type="button" class="btn pri" onclick={() => { if (!app.playing && app.g >= app.lastGen) app.setGen(0); app.playing = !app.playing }}>{app.playing ? 'Pausa' : 'Reproducir'}</button>
        <button type="button" class="btn" aria-label="Generación anterior" onclick={() => { app.playing = false; app.setGen(app.g - 1) }}>‹</button>
        <button type="button" class="btn" aria-label="Generación siguiente" onclick={() => { app.playing = false; app.setGen(app.g + 1) }}>›</button>
        <input type="range" min="0" max={app.lastGen} value={app.g} aria-label="Generación" oninput={(e) => { app.playing = false; app.setGen(+(e.target as HTMLInputElement).value) }} />
        <button type="button" class="btn" onclick={() => (app.speed = app.speed === 1 ? 3 : app.speed === 3 ? 0.5 : 1)}>×{app.speed}</button>
      </div>
    {/if}
    <div class="gen">Generación <b>{app.g}</b> · {evaluations.toLocaleString('es-MX')} evaluaciones</div>
  </div>
  {#if showLive && !app.live}
    <form class="live" onsubmit={(e) => { e.preventDefault(); showLive = false; startLive() }}>
      <span>Corrida en vivo en el servidor:</span>
      <label>Escenario <select bind:value={liveScenario}>{#each scenarios as s (s.name)}<option value={s.name}>{s.name} ({s.genes} genes)</option>{/each}</select></label>
      <label>Población <input type="number" min="4" max="1000" bind:value={livePop} /></label>
      <label>Generaciones <input type="number" min="1" max="5000" bind:value={liveGens} /></label>
      <label>Semilla <input type="number" min="0" bind:value={liveSeed} /></label>
      <button type="submit" class="btn pri">Iniciar</button>
      <button type="button" class="btn" onclick={() => (showLive = false)}>Cancelar</button>
    </form>
  {/if}
  {#if app.error && app.gens.length}<p class="errline">{app.error}</p>{/if}
</header>

<style>
  .top { position: sticky; top: 0; z-index: 20; background: var(--panel); border-bottom: 1px solid var(--line); }
  .tin { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 14px; padding: 8px max(1.5vw, 14px); }
  .brand { font-weight: 700; font-size: 18px; white-space: nowrap; }
  .brand i { display: inline-block; width: 10px; height: 10px; background: var(--acc); border-radius: 2px; margin-right: 8px; }
  .tl { display: flex; align-items: center; gap: 8px; flex: 1 1 360px; }
  .tl input[type='range'] { flex: 1; accent-color: var(--acc); height: 28px; }
  .gen { font-variant-numeric: tabular-nums; white-space: nowrap; font-size: 14px; color: var(--mute); }
  .gen b { color: var(--ink); font-size: 16px; }
  .vh { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }
  .live { display: flex; flex-wrap: wrap; gap: 8px 12px; align-items: center; padding: 0 max(1.5vw, 14px) 10px; font-size: 14px; }
  .live input { width: 90px; min-height: 40px; border: 1px solid #cfd6de; border-radius: 8px; padding: 0 8px; font-size: 16px; }
  .errline { margin: 0; padding: 0 max(1.5vw, 14px) 8px; color: var(--bad); font-size: 14px; }
</style>
