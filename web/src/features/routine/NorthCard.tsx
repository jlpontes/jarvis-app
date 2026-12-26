import type { Week } from '@/api/client'
import { formatMinutes } from './day'

/** O Norte: a meta que dá sentido à rotina e as horas já investidas nela. */
export function NorthCard({ north }: { north: Week['north'] }) {
  if (!north.text && north.total_minutes === 0) return null
  const totals = [
    { label: 'Nesta semana', minutes: north.week_minutes },
    { label: 'No mês', minutes: north.month_minutes },
    { label: 'No total', minutes: north.total_minutes },
  ]
  return (
    <section aria-label="Norte" className="rounded-2xl border bg-card p-5">
      <p className="text-xs font-semibold tracking-wider text-muted-foreground uppercase">Norte</p>
      {north.text && <p className="mt-1 text-base font-medium text-balance">{north.text}</p>}
      <dl className="mt-4 grid grid-cols-3 gap-3">
        {totals.map(({ label, minutes }) => (
          <div key={label}>
            <dt className="text-xs text-muted-foreground">{label}</dt>
            <dd className="text-lg font-semibold tracking-tight tabular-nums">{minutes ? formatMinutes(minutes) : '0h'}</dd>
          </div>
        ))}
      </dl>
    </section>
  )
}
