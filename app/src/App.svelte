<script lang="ts">
  import { onMount } from 'svelte'
  import ClusterPane from './components/ClusterPane.svelte'
  import FrontPane from './components/FrontPane.svelte'
  import PlanPanes from './components/PlanPanes.svelte'
  import TabsPane from './components/TabsPane.svelte'
  import TopBar from './components/TopBar.svelte'
  import { app } from './lib/state.svelte'
  import { STEPS, type PaneId } from './lib/story'

  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches
  const ALL: PaneId[] = ['cluster', 'front', 'plan', 'services', 'genome', 'score', 'tabs']
  const shown = $derived<PaneId[]>(app.mode === 'explore' ? ['cluster', 'front', 'plan', 'tabs'] : STEPS[app.step].show)
  const sideBySide = $derived(shown.includes('cluster') && shown.includes('front'))
  const step = $derived(STEPS[app.step])
  const ctx = $derived({
    services: app.S,
    servers: app.M,
    genes: 3 * app.S * app.M,
    traffic: app.scenario?.params.traffic ?? 0,
    pop: app.gens[0]?.F.length ?? 0,
    evaluations: app.gens[app.lastGen]?.evaluations ?? 0,
  })

  function goStep(i: number): void {
    app.step = Math.max(0, Math.min(STEPS.length - 1, i))
    if (!app.seen.includes(app.step)) app.seen = [...app.seen, app.step]
    const s = STEPS[app.step]
    app.down = []
    if (s.tab) app.tab = s.tab
    app.selKey = s.pick
    app.selIdx = null
    app.setGen(s.gen === 'first' ? 0 : app.lastGen)
    app.playing = !!s.play && !reduce
  }

  onMount(() => {
    app.init().then(() => goStep(0))
    let last = performance.now()
    let acc = 0
    let raf = 0
    const loop = (now: number) => {
      const dt = Math.min(80, now - last)
      last = now
      if (app.playing && !app.live) {
        acc += dt * app.speed
        if (acc > 220) {
          acc = 0
          if (app.g >= app.lastGen) app.playing = false
          else app.setGen(app.g + 1)
        }
      }
      raf = requestAnimationFrame(loop)
    }
    raf = requestAnimationFrame(loop)
    const key = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement).tagName === 'INPUT' || (e.target as HTMLElement).tagName === 'SELECT') return
      if (e.key === ' ') { e.preventDefault(); app.playing = !app.playing }
      else if (e.key === 'ArrowRight') { app.playing = false; app.setGen(app.g + 1) }
      else if (e.key === 'ArrowLeft') { app.playing = false; app.setGen(app.g - 1) }
    }
    addEventListener('keydown', key)
    return () => { cancelAnimationFrame(raf); removeEventListener('keydown', key) }
  })
</script>

<TopBar onMode={(m) => { app.mode = m; if (m === 'guide') goStep(app.step); else if (app.selKey === 'empty') app.select('balanced') }} />

{#if app.loading}
  <p class="msg">Cargando la corrida…</p>
{:else if app.error && !app.gens.length}
  <p class="msg">No se pudieron cargar los datos: {app.error}</p>
{:else}
  <div class="shell" class:explore={app.mode === 'explore'}>
    {#if app.mode === 'guide'}
      <aside class="rail" aria-label="Recorrido guiado">
        <div class="steps">
          {#each STEPS as s, i (s.title)}
            <button type="button" class:on={i === app.step} class:seen={app.seen.includes(i)} aria-label={`Paso ${i + 1}: ${s.title}`} onclick={() => goStep(i)}>{i + 1}</button>
          {/each}
        </div>
        <section class="story" aria-live="polite">
          <small>Paso {app.step + 1} de {STEPS.length}</small>
          <h2>{step.title}</h2>
          {#each step.text(ctx) as p, i (i)}<p>{p}</p>{/each}
          <p class="do">{step.todo}</p>
          <div class="nav">
            <button type="button" class="btn" disabled={app.step === 0} onclick={() => goStep(app.step - 1)}>Anterior</button>
            <button type="button" class="btn pri" onclick={() => (app.step < STEPS.length - 1 ? goStep(app.step + 1) : (app.mode = 'explore'))}>
              {app.step < STEPS.length - 1 ? 'Siguiente' : 'Explorar'}
            </button>
          </div>
        </section>
      </aside>
    {/if}
    <main class="stage">
      {#each ALL.filter((p) => shown.includes(p)).sort((a, b) => (app.mode === 'explore' ? 0 : shown.indexOf(a) - shown.indexOf(b))) as pane (pane)}
        <div class="slot" class:wide={!(sideBySide && (pane === 'cluster' || pane === 'front'))}>
          {#if pane === 'cluster'}<ClusterPane />
          {:else if pane === 'front'}<FrontPane showBaselines={app.mode === 'explore' || app.step >= 5} />
          {:else if pane === 'tabs'}<TabsPane showTabs={app.mode === 'explore'} />
          {:else}<PlanPanes {pane} />{/if}
        </div>
      {/each}
    </main>
  </div>
{/if}

<style>
  .msg { padding: 40px max(1.5vw, 14px); font-size: 16px; }
  .shell { display: grid; gap: 12px; padding: 10px max(1.5vw, 14px) 28px; grid-template-columns: 300px minmax(0, 1fr); align-items: start; }
  .shell.explore { grid-template-columns: minmax(0, 1fr); }
  @media (max-width: 1000px) { .shell { grid-template-columns: minmax(0, 1fr); } }
  .rail { display: grid; gap: 10px; }
  @media (min-width: 1001px) { .rail { position: sticky; top: 70px; } }
  .steps { display: flex; gap: 4px; flex-wrap: wrap; }
  .steps button { flex: 1 1 40px; border: 0; min-height: 40px; border-radius: 8px; background: var(--panel); font-weight: 700; color: var(--mute); }
  .steps button.seen { color: var(--ink); }
  .steps button.on { background: var(--slate); color: #fff; }
  .story { background: var(--panel); border-radius: 12px; padding: 16px; }
  .story small { color: var(--mute); font-size: 13px; }
  .story h2 { margin: 2px 0 8px; font-size: 22px; line-height: 1.15; letter-spacing: -0.01em; }
  .story p { margin: 0 0 10px; }
  .do { background: var(--accs); border-radius: 8px; padding: 8px 10px; font-size: 14px; }
  .nav { display: flex; gap: 8px; margin-top: 12px; }
  .nav .btn { flex: 1; }
  .stage { display: grid; gap: 12px; grid-template-columns: repeat(2, minmax(0, 1fr)); }
  @media (max-width: 1180px) { .stage { grid-template-columns: minmax(0, 1fr); } }
  .slot.wide { grid-column: 1 / -1; }
</style>
