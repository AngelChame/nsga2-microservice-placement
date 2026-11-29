import type { SelKey, Tab } from './state.svelte'

export type PaneId = 'cluster' | 'front' | 'plan' | 'services' | 'genome' | 'score' | 'tabs'

export interface Step {
  title: string
  show: PaneId[]
  gen: 'first' | 'last'
  pick: SelKey
  play?: boolean
  tab?: Tab
  text: (ctx: StoryContext) => string[]
  todo: string
}

export interface StoryContext {
  services: number
  servers: number
  genes: number
  traffic: number
  pop: number
  evaluations: number
}

/** Guided mode of the approved draft 2: six steps, each showing only what it needs. */
export const STEPS: Step[] = [
  {
    title: 'El problema',
    show: ['services', 'cluster'],
    gen: 'first',
    pick: 'empty',
    text: (c) => [
      `Una tienda en línea se divide en ${c.services} microservicios, y hay que repartirlos en ${c.servers} servidores. Los servidores más confiables cuestan más.`,
      `Cada servicio necesita CPU y recibe una parte de las ${c.traffic} peticiones por segundo. El frontend llama a todos los demás, así que separarlos en servidores distintos suma latencia de red.`,
    ],
    todo: 'Gira el clúster: los racks están vacíos. Arriba de cada uno ves su capacidad usada.',
  },
  {
    title: `Un plan son muchos genes`,
    show: ['genome', 'cluster', 'plan'],
    gen: 'first',
    pick: 'balanced',
    text: (c) => [
      `El algoritmo no escribe planes a mano: cada plan es una lista de ${c.genes} números entre 0 y 1. Por cada servicio y servidor hay tres: si existe réplica, cuánta CPU lleva y qué parte del tráfico atiende.`,
      'Arriba ves esos genes y lo que significan, y el clúster los dibuja: cada fila de color es 1 CPU de ese servicio.',
    ],
    todo: 'Este plan es de la generación 0, hecho al azar. Prueba los botones del plan para ver otros.',
  },
  {
    title: 'Cómo se califica',
    show: ['score', 'cluster', 'plan'],
    gen: 'first',
    pick: 'balanced',
    text: () => [
      'Cada plan recibe tres calificaciones. El costo suma la CPU y las réplicas. La latencia usa una cola por réplica: con poca CPU, la espera se dispara. La disponibilidad es la probabilidad de que todos los servicios sigan vivos cuando fallan servidores.',
      'Las tres chocan: más réplicas y servidores caros mejoran latencia y disponibilidad, pero cuestan más.',
    ],
    todo: 'Haz clic en un rack para apagarlo y ve qué servicios se quedan sin réplica.',
  },
  {
    title: 'La población evoluciona',
    show: ['front', 'cluster', 'tabs'],
    gen: 'first',
    pick: 'balanced',
    play: true,
    tab: 'conv',
    text: (c) => [
      `El NSGA-II mantiene ${c.pop} planes. En cada generación cruza y muta los mejores, y conserva los que nadie supera en los tres objetivos a la vez.`,
      'Los puntos naranjas son el frente actual. Mira cómo bajan hacia la esquina de abajo a la izquierda: más barato y más rápido.',
    ],
    todo: 'Dale a Reproducir o arrastra la barra de generaciones.',
  },
  {
    title: 'El frente de Pareto',
    show: ['front', 'cluster', 'plan'],
    gen: 'last',
    pick: 'balanced',
    text: () => [
      'Al final no hay un único ganador: hay un frente de compromisos. Ninguno de esos planes se puede mejorar en un objetivo sin empeorar otro.',
      'Equilibrado es el plan con el mejor compromiso tras normalizar los tres objetivos (knee point).',
    ],
    todo: 'Haz clic en cualquier punto naranja, o usa Más barato, Más rápido y Más disponible.',
  },
  {
    title: '¿Es mejor que el azar?',
    show: ['front', 'tabs'],
    gen: 'last',
    pick: 'balanced',
    tab: 'cmp',
    text: (c) => [
      `Con las mismas ${c.evaluations.toLocaleString('es-MX')} evaluaciones, se compara contra una búsqueda al azar y contra la regla simple (todo en los dos servidores más confiables), que da un solo plan.`,
      'El hipervolumen mide cuánto del espacio de objetivos cubre cada frente: más es mejor.',
    ],
    todo: 'Cambia el eje a Disponibilidad para ver el otro compromiso, o pasa a Explorar.',
  },
]
