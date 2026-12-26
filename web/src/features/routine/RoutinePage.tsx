import { ChevronRight, SlidersHorizontal } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'
import type { DayItem, DayPlan } from '@/api/client'
import { ErrorState, LoadingRows } from '@/components/StatusViews'
import { Button } from '@/components/ui/button'
import { formatDue, todayISO } from '@/lib/dates'
import { useAgenda } from '@/features/agenda/useAgenda'
import { AmountSheet } from './AmountSheet'
import { withEvents } from './day'
import { EmptyRoutine } from './EmptyRoutine'
import { HabitList } from './HabitList'
import { ModeChips } from './ModeChips'
import { NorthCard } from './NorthCard'
import { useDay, useWeek } from './useRoutine'
import { WeekHabits, WeekStrip } from './WeekView'

const HEADING = 'mb-2 text-xs font-semibold tracking-wider text-muted-foreground uppercase'

export function RoutinePage() {
  const today = todayISO()
  const [date, setDate] = useState(today)
  const day = useDay(date)
  const week = useWeek(date)
  const error = day.error ?? week.error

  return (
    <section className="flex flex-col gap-6">
      <header className="flex items-center justify-between gap-4">
        <h1 className="text-xl font-semibold tracking-tight">Rotina</h1>
        <Button asChild variant="outline" className="h-11 gap-2 px-4">
          <Link to="/rotina/ajustes">
            <SlidersHorizontal aria-hidden />
            Ajustes
          </Link>
        </Button>
      </header>

      {error && (
        <ErrorState
          message={error.message}
          onRetry={() => {
            void day.refetch()
            void week.refetch()
          }}
        />
      )}
      {week.data && <WeekStrip week={week.data} selected={date} today={today} onSelect={setDate} />}
      {!error && day.isPending && <LoadingRows />}
      {day.data && <Day plan={day.data} today={today} />}
      {week.data && week.data.habits.length > 0 && (
        <div>
          <h2 className={HEADING}>Semana</h2>
          <WeekHabits week={week.data} />
        </div>
      )}
      {week.data && <NorthCard north={week.data.north} />}
      <nav aria-label="Mais da rotina" className="divide-y rounded-[var(--radius)] border bg-card">
        <MoreLink to={`/revisao?semana=${date}`} title="Revisão da semana" hint="O que foi mantido, o que aprendi e o próximo tema" />
        <MoreLink to="/agenda" title="Agenda" hint="Compromissos, aulas e provas" />
        <MoreLink to="/aprendizado" title="Aprendizado" hint="O que você descobriu, com busca" />
        <MoreLink to="/memoria" title="Memória" hint="O que o Jarvis sabe sobre você" />
        <MoreLink to="/treino" title="Treino" hint="Os treinos do GymApp" />
        <MoreLink to="/comecar" title="Primeiros passos" hint="O que falta contar ao Jarvis" />
      </nav>
    </section>
  )
}

function MoreLink({ to, title, hint }: { to: string; title: string; hint: string }) {
  return (
    <Link to={to} className="flex min-h-14 items-center justify-between gap-3 px-4 py-2.5 hover:bg-muted/50">
      <span className="min-w-0">
        <span className="block text-sm font-medium">{title}</span>
        <span className="block text-xs text-muted-foreground">{hint}</span>
      </span>
      <ChevronRight className="size-4 shrink-0 text-muted-foreground" aria-hidden />
    </Link>
  )
}

function Day({ plan, today }: { plan: DayPlan; today: string }) {
  const [open, setOpen] = useState<DayItem | null>(null)
  const future = plan.date > today
  const habits = plan.items.filter((item) => item.habit_id !== null)
  const agenda = useAgenda(plan.date, 1)
  const timed = withEvents(plan.items, agenda.data?.events ?? [])
    .filter((item) => item.start_time !== null)
    .toSorted((a, b) => (a.start_time ?? '').localeCompare(b.start_time ?? ''))

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h2 className={HEADING}>Modo · {formatDue(plan.date, today)}</h2>
        <ModeChips plan={plan} />
      </div>
      {plan.items.length === 0 && <EmptyRoutine mode={plan.mode_name} />}
      {habits.length > 0 && (
        <div>
          <h2 className={HEADING}>
            Hábitos · {plan.kept} de {plan.expected}
          </h2>
          <HabitList items={habits} date={plan.date} readOnly={future} onOpen={setOpen} />
        </div>
      )}
      {timed.length > 0 && (
        <div>
          <h2 className={HEADING}>Horários</h2>
          <ol className="flex flex-col gap-2 border-l pl-4">
            {timed.map((item) => (
              <li key={`${item.start_time}-${item.title}`} className="flex items-baseline gap-3 text-sm">
                <span className="w-24 shrink-0 text-muted-foreground tabular-nums">
                  {item.start_time}
                  {item.end_time && `–${item.end_time}`}
                </span>
                <span className="min-w-0 break-words">{item.title}</span>
              </li>
            ))}
          </ol>
        </div>
      )}
      <AmountSheet item={open} date={plan.date} onClose={() => setOpen(null)} />
    </div>
  )
}
