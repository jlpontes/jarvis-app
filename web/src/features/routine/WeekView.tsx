import { ChevronLeft, ChevronRight } from 'lucide-react'
import type { Level, Week } from '@/api/client'
import { Button } from '@/components/ui/button'
import { addDays, formatDue, WEEKDAYS_FROM_MONDAY } from '@/lib/dates'
import { cn } from '@/lib/utils'
import { ProgressRing } from './ProgressRing'

type StripProps = { week: Week; selected: string; today: string; onSelect: (date: string) => void }

/** Os 7 dias, cada um com o anel do que foi mantido. */
export function WeekStrip({ week, selected, today, onSelect }: StripProps) {
  return (
    <div className="flex items-center gap-1">
      <Button variant="ghost" size="icon" className="h-11 w-8" aria-label="Semana anterior" onClick={() => onSelect(addDays(selected, -7))}>
        <ChevronLeft aria-hidden />
      </Button>
      <div className="grid flex-1 grid-cols-7">
        {week.days.map((day, i) => {
          const share = day.expected ? day.kept / day.expected : 0
          return (
            <button
              key={day.date}
              type="button"
              aria-pressed={day.date === selected}
              aria-label={`${formatDue(day.date, today)}, modo ${day.mode_name}, ${day.kept} de ${day.expected} hábitos`}
              onClick={() => onSelect(day.date)}
              className={cn(
                'flex flex-col items-center gap-1.5 rounded-xl py-2 text-xs text-muted-foreground transition-colors',
                day.date === selected ? 'bg-accent text-accent-foreground' : 'hover:bg-muted',
              )}
            >
              <span>{WEEKDAYS_FROM_MONDAY[i]}</span>
              <span className={cn('text-sm tabular-nums', day.date === today && 'font-bold text-primary')}>{Number(day.date.slice(8))}</span>
              <ProgressRing value={share} done={share >= 1} className="size-4 [&>svg:last-child]:size-2.5" />
            </button>
          )
        })}
      </div>
      <Button variant="ghost" size="icon" className="h-11 w-8" aria-label="Próxima semana" onClick={() => onSelect(addDays(selected, 7))}>
        <ChevronRight aria-hidden />
      </Button>
    </div>
  )
}

const LEVEL_LABEL: Record<Level, string> = {
  none: 'sem registro',
  started: 'começou',
  kept: 'mínimo mantido',
  full: 'meta cheia',
}

/** Um ponto por dia: cheio = meta, claro = mínimo. Dia sem registro é só um dia sem registro. */
export function WeekHabits({ week }: { week: Week }) {
  return (
    <ul className="flex flex-col gap-3 rounded-[var(--radius)] border bg-card p-4">
      {week.habits.map((habit) => (
        <li key={habit.habit_id} className="flex items-center justify-between gap-3">
          <span className="min-w-0 flex-1 truncate text-sm">{habit.name}</span>
          <span className="flex gap-1.5">
            {habit.levels.map((level, i) => (
              <span
                key={WEEKDAYS_FROM_MONDAY[i]}
                className={cn(
                  'size-2.5 rounded-full bg-foreground/10',
                  level === 'full' && 'bg-primary',
                  level === 'kept' && 'bg-primary/55',
                  level === 'started' && 'bg-primary/25',
                )}
              >
                <span className="sr-only">{`${WEEKDAYS_FROM_MONDAY[i]}: ${LEVEL_LABEL[level]}`}</span>
              </span>
            ))}
          </span>
          <span className="w-10 shrink-0 text-right text-xs text-muted-foreground tabular-nums">
            {habit.count}
            {habit.weekly_target && ` de ${habit.weekly_target}`}
          </span>
        </li>
      ))}
    </ul>
  )
}
