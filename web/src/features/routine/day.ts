import type { AgendaEvent, DayItem, Unit } from '@/api/client'

/** Fez o mínimo ou mais: o hábito está mantido. */
export function isKept(item: Pick<DayItem, 'level'>): boolean {
  return item.level === 'kept' || item.level === 'full'
}

export function formatMinutes(minutes: number): string {
  if (minutes < 60) return `${minutes} min`
  const rest = minutes % 60
  return `${Math.floor(minutes / 60)}h${rest ? String(rest).padStart(2, '0') : ''}`
}

export function formatAmount(amount: number, unit: Unit | null): string {
  if (unit === 'minutes') return formatMinutes(amount)
  if (unit === 'pages') return amount === 1 ? '1 página' : `${amount} páginas`
  return amount ? 'feito' : ''
}

/** A linha de baixo de um hábito: o que foi feito, ou a meta. Nunca uma cobrança. */
export function habitStatus(item: DayItem): string {
  const parts: string[] = []
  if (item.unit !== 'check' && item.amount > 0) {
    parts.push(
      item.target && item.amount < item.target
        ? `${formatAmount(item.amount, item.unit)} de ${formatAmount(item.target, item.unit)}`
        : formatAmount(item.amount, item.unit),
    )
  } else if (item.unit !== 'check' && item.target) {
    parts.push(formatAmount(item.target, item.unit))
  }
  if (item.level === 'kept' && item.min_target) parts.push('mínimo mantido')
  if (item.weekly_target) parts.push(`${item.week_count} de ${item.weekly_target} na semana`)
  if (item.optional) parts.push('hoje é bônus')
  return parts.join(' · ')
}

const minutesOf = (clock: string) => Number(clock.slice(0, 2)) * 60 + Number(clock.slice(3))
/** Um compromisso sem hora de fim ("Acordar") ocupa a tela por meia hora. */
const OPEN_END = 30

/** A agenda entra no dia. Ela é mais precisa: “Cálculo, 19:00” toma o lugar de “Aula, 19:00”. */
export function withEvents(items: readonly DayItem[], events: readonly AgendaEvent[]): DayItem[] {
  const timed = events.filter((event) => event.start_time !== null && !event.skipped)
  const starts = new Set(timed.map((event) => event.start_time))
  return [
    ...items.filter((item) => item.habit_id !== null || !starts.has(item.start_time)),
    ...timed.map(
      (event): DayItem => ({
        habit_id: null,
        title: event.title,
        note: event.place,
        start_time: event.start_time,
        end_time: event.end_time,
        target: null,
        min_target: null,
        unit: null,
        north: false,
        amount: 0,
        level: 'none',
        weekly_target: null,
        week_count: 0,
        optional: false,
      }),
    ),
  ]
}

export type NowNext = { current: DayItem | null; next: DayItem | null }

/** O que está acontecendo agora e o que vem depois. O que já foi feito sai da frente. */
export function nowAndNext(items: readonly DayItem[], clock: string): NowNext {
  const now = minutesOf(clock)
  const timed = items
    .filter((item) => item.start_time !== null && !isKept(item))
    .toSorted((a, b) => (a.start_time ?? '').localeCompare(b.start_time ?? ''))
  const last = timed.at(-1)
  const running = timed.filter((item) => {
    const start = minutesOf(item.start_time ?? '')
    const end = item.end_time ? minutesOf(item.end_time) : item === last ? 24 * 60 : start + OPEN_END
    return start <= now && now < end
  })
  return {
    current: running.at(-1) ?? null,
    next: timed.find((item) => minutesOf(item.start_time ?? '') > now) ?? null,
  }
}
