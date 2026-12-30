import type { ChartUnit, Series } from '@/api/client'

export type Tick = { value: number; label: string }
export type Scale = { low: number; high: number; ticks: Tick[] }

/** O passo redondo logo acima: 0,37 → 0,5; 1.800 → 2.000. */
function roundStep(rough: number): number {
  const power = 10 ** Math.floor(Math.log10(rough))
  return ([1, 2, 5].find((n) => n * power >= rough * 0.999) ?? 10) * power
}

/** Quantos do valor cru cabem em 1 do eixo: reais em centavos, horas em minutos. */
function perUnit(unit: ChartUnit, most: number): number {
  if (unit === 'money' || unit === 'hundredths') return 100
  return unit === 'minutes' && most >= 120 ? 60 : 1
}

function label(value: number, unit: ChartUnit, hours: boolean, thousands: boolean): string {
  if (value === 0) return '0'
  if (unit === 'minutes') return hours ? `${value.toLocaleString('pt-BR')}h` : `${value} min`
  if (thousands) return `${(value / 1000).toLocaleString('pt-BR')} mil`
  return value.toLocaleString('pt-BR')
}

/**
 * O eixo. Barras partem sempre do zero, senão a altura mente. Uma linha pode partir de outro lugar,
 * para que uma mudança pequena apareça; os números do eixo dizem de onde.
 */
export function scaleOf({ form, unit, points, target }: Pick<Series, 'form' | 'unit' | 'points' | 'target'>): Scale {
  const values = points.flatMap((point) => (point.value === null ? [] : [point.value]))
  if (target) values.push(target.value)
  const most = Math.max(...values, 0)
  const least = Math.min(...values)
  const each = perUnit(unit, most)
  const fromZero = form === 'bars' || values.length === 0 || (least >= 0 && least < most * 0.4)
  const start = (fromZero ? Math.min(0, least) : least) / each
  const end = most / each
  // Dias, páginas e tarefas não têm metade.
  const whole = unit === 'amount' || unit === 'minutes'
  const step = Math.max(roundStep((end - start || Math.abs(end) || 1) / 3), whole ? 1 : 0.01)
  const low = Math.floor(start / step + 1e-9) * step
  const steps = Math.max(1, Math.ceil((end - low) / step - 1e-9))
  const thousands = low + steps * step >= 10_000 // no eixo todo, para não misturar “5.000” com “10 mil”
  const ticks = Array.from({ length: steps + 1 }, (_, i) => {
    const value = Math.round((low + i * step) * 100) / 100
    return { value: value * each, label: label(value, unit, each === 60, thousands) }
  })
  return { low: ticks[0].value, high: ticks[steps].value, ticks }
}

/** De 0 (embaixo) a 100 (em cima). */
export function heightOf(value: number, { low, high }: Scale): number {
  return ((value - low) / (high - low)) * 100
}

/** Os trechos da linha. Um trecho que chega num valor estimado é estimativa. */
export function segments(points: Series['points'], scale: Scale): { estimated: boolean; path: string }[] {
  const found: { estimated: boolean; path: string }[] = []
  points.forEach((point, i) => {
    const before = points[i - 1]
    if (point.value === null || !before || before.value === null) return
    const at = (index: number, value: number) => `${((index + 0.5) / points.length) * 100} ${100 - heightOf(value, scale)}`
    const last = found.at(-1)
    if (last && last.estimated === point.estimated) last.path += ` L ${at(i, point.value)}`
    else found.push({ estimated: point.estimated, path: `M ${at(i - 1, before.value)} L ${at(i, point.value)}` })
  })
  return found
}
