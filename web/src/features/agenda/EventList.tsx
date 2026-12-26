import type { AgendaEvent, Holiday } from '@/api/client'
import { formatDue } from '@/lib/dates'
import { cn } from '@/lib/utils'

export function eventHours(event: AgendaEvent): string {
  if (!event.start_time) return 'o dia todo'
  return event.end_time ? `${event.start_time}–${event.end_time}` : event.start_time
}

type Props = { events: AgendaEvent[]; holidays?: Holiday[]; today: string; onOpen?: (event: AgendaEvent) => void }

/** Os compromissos agrupados por dia. Os de calendário assinado só se leem. */
export function EventList({ events, holidays = [], today, onOpen }: Props) {
  const days = [...new Set([...holidays, ...events].map((item) => item.date))].toSorted()
  return (
    <ol className="flex flex-col gap-4">
      {days.map((day) => (
        <li key={day}>
          <h3 className="mb-1.5 text-sm font-medium first-letter:uppercase">
            {formatDue(day, today)}
            {holidays
              .filter((found) => found.date === day)
              .map((found) => (
                <span key={found.name} className="ml-2 font-normal text-muted-foreground">
                  feriado: {found.name}
                </span>
              ))}
          </h3>
          <ul className="divide-y rounded-[var(--radius)] border bg-card empty:hidden">
            {events
              .filter((event) => event.date === day)
              .map((event) => (
                <li key={event.key}>
                  {onOpen && event.id !== null ? (
                    <button type="button" onClick={() => onOpen(event)} className="block w-full rounded-md text-left hover:bg-muted/50">
                      <Row event={event} />
                    </button>
                  ) : (
                    <Row event={event} />
                  )}
                </li>
              ))}
          </ul>
        </li>
      ))}
    </ol>
  )
}

function Row({ event }: { event: AgendaEvent }) {
  const details = [event.skipped && 'neste dia não tem', event.missed && 'faltou', event.place, event.weekly && 'toda semana', event.yearly && 'todo ano', event.source].filter(Boolean)
  return (
    <span className="flex min-h-14 items-center gap-4 px-4 py-2.5">
      <span className="w-24 shrink-0 text-sm text-muted-foreground tabular-nums">{eventHours(event)}</span>
      <span className="min-w-0 flex-1">
        <span className={cn('block text-sm break-words', event.skipped && 'text-muted-foreground line-through')}>{event.title}</span>
        {details.length > 0 && <span className="block truncate text-xs text-muted-foreground">{details.join(' · ')}</span>}
      </span>
    </span>
  )
}
