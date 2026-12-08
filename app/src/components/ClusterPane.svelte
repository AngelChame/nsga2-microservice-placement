<script lang="ts">
  import { onDestroy, onMount } from 'svelte'
  import { ClusterScene, SERVICE_COLORS } from '../lib/cluster'
  import { app } from '../lib/state.svelte'

  let canvas: HTMLCanvasElement
  let scene: ClusterScene | null = null
  let failed = $state(false)
  let tags = $state<{ x: number; y: number; text: string; down: boolean }[]>([])
  let hover = $state<{ j: number; x: number; y: number } | null>(null)
  let raf = 0
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches

  const failText = $derived.by(() => {
    if (app.selKey === 'empty' || !app.scenario) return ''
    if (!app.down.length) return 'Todos los servidores encendidos.'
    const g = app.grid
    const dead = app.scenario.services
      .filter((_, i) => !g.exist[i].some((e, j) => e && !app.down.includes(j)))
      .map((s) => s.name)
    const names = [...app.down].sort().map((j) => app.scenario!.servers[j].name).join(' y ')
    return dead.length
      ? `Con ${names} caído se cae el sistema: ${dead.join(', ')} se queda${dead.length > 1 ? 'n' : ''} sin réplica viva.`
      : `Con ${names} caído, los ${app.S} servicios siguen vivos gracias a sus réplicas.`
  })

  /** Services with a replica on the hovered server, with their CPU and share of traffic. */
  const hoverList = $derived.by(() => {
    if (!hover || !app.scenario || app.selKey === 'empty') return null
    const j = hover.j
    const g = app.grid
    const items = app.scenario.services
      .map((s, i) => ({ name: s.name, i, on: g.exist[i]?.[j], cpu: g.cpu[i]?.[j] ?? 0, share: g.share[i]?.[j] ?? 0 }))
      .filter((s) => s.on)
    return { server: app.scenario.servers[j].name, down: app.down.includes(j), items }
  })

  function build(): void {
    scene?.dispose()
    if (!app.scenario) return
    try {
      scene = new ClusterScene(canvas, app.scenario.servers, app.scenario.services.map((s) => s.v), reduce)
      scene.resize(canvas.clientWidth, canvas.clientHeight)
    } catch {
      failed = true
      scene = null
    }
  }

  let builtFor = ''
  $effect(() => {
    const key = app.scenario ? `${app.scenario.name}:${app.M}` : ''
    if (key && key !== builtFor) {
      builtFor = key
      build()
    }
  })
  $effect(() => {
    scene?.setPlan(app.grid)
  })
  $effect(() => {
    if (scene) scene.down = [...app.down]
  })

  onMount(() => {
    const ro = new ResizeObserver(() => scene?.resize(canvas.clientWidth, canvas.clientHeight))
    ro.observe(canvas)
    const io = new IntersectionObserver((es) => es.forEach((e) => scene && (scene.visible = e.isIntersecting)))
    io.observe(canvas)
    let last = performance.now()
    let n = 0
    const loop = (now: number) => {
      scene?.frame(Math.min(80, now - last))
      last = now
      if (scene && n++ % 2 === 0) tags = scene.labels()
      raf = requestAnimationFrame(loop)
    }
    raf = requestAnimationFrame(loop)
    return () => {
      ro.disconnect()
      io.disconnect()
    }
  })
  onDestroy(() => {
    cancelAnimationFrame(raf)
    scene?.dispose()
  })

  let drag: { x: number; az: number; moved: boolean } | null = null
  function down(e: PointerEvent): void {
    if (!scene) return
    drag = { x: e.clientX, az: scene.azimuth, moved: false }
    canvas.setPointerCapture(e.pointerId)
  }
  function move(e: PointerEvent): void {
    if (!scene) return
    if (!drag) {
      const r = canvas.getBoundingClientRect()
      const x = e.clientX - r.left
      const y = e.clientY - r.top
      const j = e.pointerType === 'mouse' ? scene.pick(x, y) : -1
      hover = j >= 0 ? { j, x, y } : null
      return
    }
    hover = null
    if (Math.abs(e.clientX - drag.x) > 4) drag.moved = true
    scene.azimuth = drag.az - (e.clientX - drag.x) * 0.008
  }
  function up(e: PointerEvent): void {
    if (drag && !drag.moved && scene && app.selKey !== 'empty') {
      const r = canvas.getBoundingClientRect()
      const j = scene.pick(e.clientX - r.left, e.clientY - r.top)
      if (j >= 0) app.toggleDown(j)
    }
    drag = null
  }
</script>

<section class="pane">
  <div class="ph">
    <h3>Clúster</h3>
    <span>1 fila de bahías ≈ 1 CPU (cada réplica tiene al menos una) · pasa el mouse sobre un rack para ver sus servicios · arrastra para girar · clic para apagarlo</span>
  </div>
  <div class="cv">
    <canvas
      bind:this={canvas}
      aria-label="Clúster en 3D del plan seleccionado"
      onpointerdown={down}
      onpointermove={move}
      onpointerup={up}
      onpointercancel={() => (drag = null)}
      onpointerleave={() => (hover = null)}
    ></canvas>
    <div class="tags">
      {#each tags as t, j (j)}
        <div class="tg" class:down={t.down} style:transform={`translate(${t.x.toFixed(1)}px,${t.y.toFixed(1)}px) translate(-50%,-115%)`}>
          {t.text}
        </div>
      {/each}
    </div>
    {#if hoverList && hover}
      <div class="hov" style:transform={`translate(${(hover.x + 14).toFixed(0)}px,${(hover.y + 14).toFixed(0)}px)`}>
        <b>{hoverList.server}{hoverList.down ? ' · caído' : ''}</b>
        {#each hoverList.items as s (s.i)}
          <span><i style:background={SERVICE_COLORS[s.i % SERVICE_COLORS.length]}></i>{s.name} · {s.cpu.toFixed(2)} CPU · {Math.round(s.share * 100)} %</span>
        {:else}
          <span>Sin réplicas</span>
        {/each}
      </div>
    {/if}
    {#if failed}
      <div class="err">Tu navegador no pudo iniciar WebGL, así que la vista 3D no se muestra. El resto funciona igual.</div>
    {/if}
  </div>
  <p class="fail">{failText}</p>
</section>

<style>
  canvas { cursor: grab; touch-action: pan-y; }
  .tags { position: absolute; inset: 0; pointer-events: none; overflow: hidden; }
  .tg { position: absolute; left: 0; top: 0; white-space: nowrap; font-size: 12.5px; line-height: 1.3; background: var(--slate); color: #fff; padding: 3px 8px; border-radius: 6px; border-bottom: 3px solid var(--acc); }
  .tg.down { background: var(--bad); border-bottom-color: #7d1d1d; }
  .hov { position: absolute; left: 0; top: 0; pointer-events: none; display: grid; gap: 2px; background: #fff; border: 1px solid var(--line); border-radius: 8px; padding: 6px 10px; font-size: 12.5px; box-shadow: 0 4px 14px rgba(0, 0, 0, 0.12); white-space: nowrap; z-index: 2; }
  .hov span { display: flex; align-items: center; gap: 6px; }
  .hov i { width: 10px; height: 10px; border-radius: 2px; }
  .fail { font-size: 14px; padding: 0 14px 12px; margin: 0; min-height: 22px; }
  .err { position: absolute; inset: 0; display: grid; place-items: center; text-align: center; padding: 20px; font-size: 14px; color: var(--mute); background: #f2f4f7; }
</style>
