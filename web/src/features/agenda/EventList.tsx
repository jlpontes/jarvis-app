import type { AgendaEvent } from '@/api/client'
import { formatDue } from '@/lib/dates'

export function eventHours(event: AgendaEvent): string {
  if (!event.start_time) return 'o dia todo'
  return event.end_time ? `${event.start_time}–${event.end_time}` : event.start_time
}

type Props = { events: AgendaEvent[]; today: string; onOpen?: (event: AgendaEvent) => void }

/** Os compromissos agrupados por dia. Os de calendário assinado só se leem. */
export function EventList({ events, today, onOpen }: Props) {
  const days = [...new Set(events.map((event) => event.date))]
  return (
    <ol className="flex flex-col gap-4">
      {days.map((day) => (
        <li key={day}>
          <h3 className="mb-1.5 text-sm font-medium first-letter:uppercase">{formatDue(day, today)}</h3>
          <ul className="divide-y rounded-[var(--radius)] border bg-card">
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
  const details = [event.place, event.weekly ? 'toda semana' : null, event.source].filter(Boolean)
  return (
    <span className="flex min-h-14 items-center gap-4 px-4 py-2.5">
      <span className="w-24 shrink-0 text-sm text-muted-foreground tabular-nums">{eventHours(event)}</span>
      <span className="min-w-0 flex-1">
        <span className="block text-sm break-words">{event.title}</span>
        {details.length > 0 && <span className="block truncate text-xs text-muted-foreground">{details.join(' · ')}</span>}
      </span>
    </span>
  )
}
