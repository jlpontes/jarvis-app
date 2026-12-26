import type { DayItem } from '@/api/client'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { formatAmount, habitStatus, isKept } from './day'
import { ProgressRing } from './ProgressRing'
import { useCheckin, useToggleHabit } from './useRoutine'

type Props = {
  items: DayItem[]
  date: string
  readOnly?: boolean
  onOpen: (item: DayItem) => void
}

/** Os hábitos do dia. O anel registra com um toque; o nome abre a quantidade. */
export function HabitList({ items, date, readOnly = false, onOpen }: Props) {
  const toggle = useToggleHabit(date)
  const checkin = useCheckin()

  return (
    <ul aria-label="Hábitos" className="divide-y rounded-[var(--radius)] border bg-card">
      {items.map((item) => {
        const done = isKept(item)
        const status = habitStatus(item)
        const detail = [status, item.note].filter(Boolean).join(' · ')
        const share = item.target ? item.amount / item.target : done ? 1 : 0
        return (
          <li key={item.habit_id} className="flex min-h-15 items-center pr-2">
            <button
              type="button"
              aria-pressed={done}
              aria-label={`Registrar “${item.title}”`}
              disabled={readOnly}
              onClick={() => toggle(item)}
              className="grid size-13 shrink-0 place-items-center rounded-full outline-none transition-transform active:scale-90 focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-50"
            >
              <ProgressRing value={share} done={done} full={item.level === 'full'} />
            </button>
            <button
              type="button"
              disabled={readOnly || item.unit === 'check'}
              onClick={() => onOpen(item)}
              className="min-w-0 flex-1 rounded-md py-2 text-left outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              <span className={cn('block text-sm break-words', done && 'text-muted-foreground')}>{item.title}</span>
              {detail && <span className="block text-xs break-words text-muted-foreground">{detail}</span>}
            </button>
            {!done && !readOnly && item.min_target !== null && item.min_target !== item.target && (
              <Button
                variant="ghost"
                className="h-11 shrink-0 px-2.5 text-xs text-muted-foreground"
                aria-label={`Registrar só o mínimo de “${item.title}”: ${formatAmount(item.min_target, item.unit)}`}
                onClick={() => checkin.mutate({ habit: String(item.habit_id), date, minimum: true })}
              >
                mín. {formatAmount(item.min_target, item.unit)}
              </Button>
            )}
          </li>
        )
      })}
    </ul>
  )
}
