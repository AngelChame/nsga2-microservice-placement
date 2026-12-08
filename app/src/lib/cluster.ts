import * as THREE from 'three'
import { rackRows } from './format'
import type { PlanGrid } from './types'

/** Service colours, shared by the cluster, the genome and the tables. */
export const SERVICE_COLORS = [
  '#ff7a45', '#ffc53d', '#40a9ff', '#36cfc9', '#b37feb', '#ff85c0',
  '#73d13d', '#597ef7', '#ffa940', '#13c2c2', '#f759ab', '#9254de',
  '#bae637', '#ff4d4f', '#69c0ff', '#ffd666',
]

const ROWS = 8 // bays per column: 1 row = 1 CPU
const COLS = 3
const MAX_PARTICLES = 80

interface ServerInfo {
  name: string
  capacity: number
}

function canvasTexture(w: number, h: number, draw: (c: CanvasRenderingContext2D) => void): THREE.CanvasTexture {
  const cv = document.createElement('canvas')
  cv.width = w
  cv.height = h
  draw(cv.getContext('2d')!)
  return new THREE.CanvasTexture(cv)
}

/**
 * Racks "C + A" (D14): dark racks on a light grid floor, coloured bays front and back,
 * metal sides with vents and a column of LEDs. Light by design: instanced meshes, two
 * lights, no shadows or post-processing, pixel ratio capped at 1.5, drawn only when visible.
 */
export class ClusterScene {
  private renderer: THREE.WebGLRenderer
  private scene = new THREE.Scene()
  private camera = new THREE.PerspectiveCamera(32, 1, 0.1, 300)
  private bays: THREE.InstancedMesh
  private leds: THREE.InstancedMesh
  private particles: THREE.InstancedMesh
  private tmp = new THREE.Object3D()
  private v = new THREE.Vector3()
  private svc = SERVICE_COLORS.map((c) => new THREE.Color(c))
  private off = new THREE.Color(0x48525f)
  private ledOff = new THREE.Color(0x2a313b)
  private dead = new THREE.Color(0x3a2a2a)
  private red = new THREE.Color(0xd64545)
  private positions: [number, number][]
  private shown: { cpu: number[][]; share: number[][] }
  private target: PlanGrid
  private parts: { i: number; a: number; b: number; u: number; v: number }[] = []
  private acc = 0
  private radius = 17
  azimuth = 0.95
  private elevation = 0.42
  down: number[] = []
  visible = true
  width = 0
  height = 0

  constructor(
    canvas: HTMLCanvasElement,
    private servers: ServerInfo[],
    private visits: number[],
    private reduceMotion: boolean,
  ) {
    const M = servers.length
    this.renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: 'low-power' })
    this.renderer.setPixelRatio(Math.min(1.5, devicePixelRatio || 1))
    this.scene.background = new THREE.Color(0xf2f4f7)
    this.scene.add(new THREE.HemisphereLight(0xffffff, 0xb8c0cc, 2.6))
    const sun = new THREE.DirectionalLight(0xffffff, 1.6)
    sun.position.set(5, 9, 6)
    this.scene.add(sun)
    this.scene.add(new THREE.GridHelper(80, 80, 0xd3d9e0, 0xe1e6ec))

    const perRow = M <= 4 ? 2 : 4
    const rows = Math.ceil(M / perRow)
    this.positions = Array.from({ length: M }, (_, j) => [
      ((j % perRow) - (perRow - 1) / 2) * 4,
      (Math.floor(j / perRow) - (rows - 1) / 2) * 4,
    ])
    this.radius = M <= 4 ? 17 : 24
    this.elevation = M <= 4 ? 0.42 : 0.6

    const drive = canvasTexture(64, 32, (x) => {
      x.fillStyle = '#e6e6e6'; x.fillRect(0, 0, 64, 32)
      x.fillStyle = '#8a8a8a'; x.fillRect(0, 0, 64, 2); x.fillRect(0, 30, 64, 2); x.fillRect(0, 0, 2, 32); x.fillRect(62, 0, 2, 32)
      x.fillStyle = '#b4b4b4'; for (let k = 0; k < 5; k++) x.fillRect(6 + k * 7, 7, 4, 18)
      x.fillStyle = '#9a9a9a'; x.fillRect(44, 9, 8, 14)
      x.fillStyle = '#fff'; x.beginPath(); x.arc(57, 16, 3, 0, 7); x.fill()
    })
    const vent = canvasTexture(128, 128, (x) => {
      x.fillStyle = '#2b3542'; x.fillRect(0, 0, 128, 128)
      for (let r = 0; r < 14; r++) {
        x.fillStyle = '#1a2029'; x.fillRect(18, 12 + r * 8, 92, 4)
        x.fillStyle = '#3b4757'; x.fillRect(18, 16 + r * 8, 92, 1)
      }
    })
    const shadow = canvasTexture(64, 64, (x) => {
      const g = x.createRadialGradient(32, 32, 2, 32, 32, 32)
      g.addColorStop(0, 'rgba(0,0,0,.35)'); g.addColorStop(1, 'rgba(0,0,0,0)')
      x.fillStyle = g; x.fillRect(0, 0, 64, 64)
    })
    for (const t of [drive, vent, shadow]) t.colorSpace = THREE.SRGBColorSpace

    const plain = new THREE.MeshLambertMaterial({ color: 0x2b3542 })
    const sides = new THREE.MeshLambertMaterial({ map: vent })
    const top = new THREE.MeshLambertMaterial({ color: 0x354152 })
    const plate = new THREE.MeshLambertMaterial({ color: 0xf5a524 })
    const dark = new THREE.MeshLambertMaterial({ color: 0x1c232d })
    this.bays = new THREE.InstancedMesh(new THREE.BoxGeometry(0.42, 0.16, 0.05), new THREE.MeshLambertMaterial({ map: drive }), M * 2 * ROWS * COLS)
    this.leds = new THREE.InstancedMesh(new THREE.BoxGeometry(0.04, 0.1, 0.1), new THREE.MeshBasicMaterial(), M * 2 * ROWS)
    const place = (o: THREE.Object3D, x: number, z: number, a: number, lx: number, y: number, d: number) => {
      o.position.set(x + lx * Math.cos(a) + d * Math.sin(a), y, z - lx * Math.sin(a) + d * Math.cos(a))
      o.rotation.set(0, a, 0)
    }
    const box = new THREE.BoxGeometry(1.8, 2.2, 1.8)
    const lid = new THREE.BoxGeometry(1.84, 0.06, 1.84)
    const frame = new THREE.BoxGeometry(1.5, 1.75, 0.04)
    const label = new THREE.BoxGeometry(0.55, 0.16, 0.04)
    const shadowGeo = new THREE.PlaneGeometry(3.6, 3.6)
    const shadowMat = new THREE.MeshBasicMaterial({ map: shadow, transparent: true, opacity: 0.55, depthWrite: false })
    let k = 0
    let kl = 0
    for (let j = 0; j < M; j++) {
      const [x, z] = this.positions[j]
      const sh = new THREE.Mesh(shadowGeo, shadowMat)
      sh.rotation.x = -Math.PI / 2
      sh.position.set(x + 0.35, 0.012, z + 0.35)
      this.scene.add(sh)
      const body = new THREE.Mesh(box, [sides, sides, top, plain, plain, plain])
      body.position.set(x, 1.1, z)
      this.scene.add(body)
      const cap = new THREE.Mesh(lid, top)
      cap.position.set(x, 2.2, z)
      this.scene.add(cap)
      for (const a of [0, Math.PI]) {
        const f = new THREE.Mesh(frame, dark)
        place(f, x, z, a, 0, 1.2, 0.905)
        this.scene.add(f)
        const p = new THREE.Mesh(label, plate)
        place(p, x, z, a, 0.45, 0.22, 0.92)
        this.scene.add(p)
        for (let r = 0; r < ROWS; r++)
          for (let c = 0; c < COLS; c++) {
            place(this.tmp, x, z, a, -0.47 + c * 0.47, 0.47 + r * 0.2, 0.94)
            this.tmp.updateMatrix()
            this.bays.setMatrixAt(k, this.tmp.matrix)
            this.bays.setColorAt(k++, this.off)
          }
      }
      for (const side of [1, -1])
        for (let r = 0; r < ROWS; r++) {
          this.tmp.rotation.set(0, 0, 0)
          this.tmp.position.set(x + side * 0.915, 0.47 + r * 0.2, z + 0.68)
          this.tmp.updateMatrix()
          this.leds.setMatrixAt(kl, this.tmp.matrix)
          this.leds.setColorAt(kl++, this.ledOff)
        }
    }
    this.scene.add(this.bays, this.leds)
    this.particles = new THREE.InstancedMesh(new THREE.SphereGeometry(0.09, 8, 6), new THREE.MeshBasicMaterial(), MAX_PARTICLES)
    this.particles.instanceMatrix.setUsage(THREE.DynamicDrawUsage)
    for (let q = 0; q < MAX_PARTICLES; q++) this.particles.setColorAt(q, new THREE.Color(0xffffff))
    this.scene.add(this.particles)

    const S = visits.length
    const zero = () => Array.from({ length: S }, () => new Array<number>(M).fill(0))
    this.shown = { cpu: zero(), share: zero() }
    this.target = { exist: Array.from({ length: S }, () => new Array<boolean>(M).fill(false)), cpu: zero(), share: zero() }
  }

  setPlan(plan: PlanGrid): void {
    this.target = plan
  }

  resize(w: number, h: number): void {
    this.width = w
    this.height = h
    if (!w || !h) return
    this.renderer.setSize(w, h, false)
    this.camera.aspect = w / h
    this.camera.updateProjectionMatrix()
  }

  /** Server index under a point of the canvas, or -1. */
  pick(x: number, y: number): number {
    let best = -1
    let bestD = 70 * 70
    this.positions.forEach(([px, pz], j) => {
      this.v.set(px, 1.1, pz).project(this.camera)
      const sx = ((this.v.x + 1) / 2) * this.width
      const sy = ((1 - this.v.y) / 2) * this.height
      const d = (sx - x) ** 2 + (sy - y) ** 2
      if (d < bestD) {
        bestD = d
        best = j
      }
    })
    return best
  }

  /** Screen position and text of each rack label. */
  labels(): { x: number; y: number; text: string; down: boolean }[] {
    return this.positions.map(([x, z], j) => {
      this.v.set(x, 2.45, z).project(this.camera)
      const used = this.shown.cpu.reduce((s, row) => s + row[j], 0)
      const down = this.down.includes(j)
      const s = this.servers[j]
      return {
        x: ((this.v.x + 1) / 2) * this.width,
        y: ((1 - this.v.y) / 2) * this.height,
        text: down ? `${s.name} · caído` : `${s.name} · ${used.toFixed(1)}/${s.capacity} CPU`,
        down,
      }
    })
  }

  frame(dt: number): void {
    const S = this.visits.length
    const M = this.servers.length
    const f = this.reduceMotion ? 1 : 1 - Math.exp(-dt / 280)
    for (let i = 0; i < S; i++)
      for (let j = 0; j < M; j++) {
        this.shown.cpu[i][j] += ((this.target.exist[i]?.[j] ? this.target.cpu[i][j] : 0) - this.shown.cpu[i][j]) * f
        this.shown.share[i][j] += ((this.target.share[i]?.[j] ?? 0) - this.shown.share[i][j]) * f
      }
    this.spawn(dt)
    if (!this.visible || !this.width) return
    const ce = Math.cos(this.elevation)
    this.camera.position.set(this.radius * ce * Math.sin(this.azimuth), 0.9 + this.radius * Math.sin(this.elevation), this.radius * ce * Math.cos(this.azimuth))
    this.camera.lookAt(0, 0.9, 0)
    let k = 0
    let kl = 0
    for (let j = 0; j < M; j++) {
      const down = this.down.includes(j)
      const rows: THREE.Color[] = []
      if (!down) {
        // about 1 row per CPU, but every replica gets at least one row of its colour
        const count = rackRows(this.shown.cpu.map((row) => row[j]), ROWS)
        count.forEach((n, i) => { for (let r = 0; r < n; r++) rows.push(this.svc[i % this.svc.length]) })
      }
      while (rows.length < ROWS) rows.push(down ? this.dead : this.off)
      for (let side = 0; side < 2; side++) for (let r = 0; r < ROWS; r++) for (let c = 0; c < COLS; c++) this.bays.setColorAt(k++, rows[r])
      for (let side = 0; side < 2; side++) for (let r = 0; r < ROWS; r++) this.leds.setColorAt(kl++, down ? this.red : rows[r] === this.off ? this.ledOff : rows[r])
    }
    this.bays.instanceColor!.needsUpdate = true
    this.leds.instanceColor!.needsUpdate = true
    let n = 0
    for (const p of this.parts) {
      const [ax, az] = this.positions[p.a]
      const [bx, bz] = this.positions[p.b]
      this.tmp.position.set(ax + (bx - ax) * p.u, 2.3 + Math.sin(p.u * Math.PI) * 1.4, az + (bz - az) * p.u)
      this.tmp.scale.setScalar(1)
      this.tmp.rotation.set(0, 0, 0)
      this.tmp.updateMatrix()
      this.particles.setMatrixAt(n, this.tmp.matrix)
      this.particles.setColorAt(n++, this.svc[p.i % this.svc.length])
    }
    for (; n < MAX_PARTICLES; n++) {
      this.tmp.scale.setScalar(0)
      this.tmp.updateMatrix()
      this.particles.setMatrixAt(n, this.tmp.matrix)
    }
    this.particles.instanceMatrix.needsUpdate = true
    if (this.particles.instanceColor) this.particles.instanceColor.needsUpdate = true
    this.renderer.render(this.scene, this.camera)
  }

  /** Requests from the frontend (service 0) to other services that sit on another server. */
  private spawn(dt: number): void {
    const S = this.visits.length
    if (this.reduceMotion || S < 2) return
    this.acc += dt
    const total = this.visits.slice(1).reduce((a, b) => a + b, 0)
    const pickServer = (row: number[]) => {
      let x = Math.random()
      for (let j = 0; j < row.length; j++) if ((x -= row[j]) <= 0) return j
      return row.length - 1
    }
    while (this.acc > 60) {
      this.acc -= 60
      if (this.parts.length >= MAX_PARTICLES || total <= 0) break
      let r = Math.random() * total
      let i = 1
      for (let k = 1; k < S; k++) if ((r -= this.visits[k]) <= 0) { i = k; break }
      if (this.shown.share[0].every((s) => s < 0.01) || this.shown.share[i].every((s) => s < 0.01)) continue
      const a = pickServer(this.shown.share[0])
      const b = pickServer(this.shown.share[i])
      if (a !== b && !this.down.includes(a) && !this.down.includes(b)) this.parts.push({ i, a, b, u: 0, v: 0.0007 + Math.random() * 0.0005 })
    }
    for (const p of this.parts) p.u += p.v * dt
    this.parts = this.parts.filter((p) => p.u < 1)
  }

  dispose(): void {
    this.renderer.dispose()
    this.scene.traverse((o) => {
      const m = o as THREE.Mesh
      m.geometry?.dispose()
    })
  }
}
