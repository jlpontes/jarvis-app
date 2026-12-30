import { ChevronLeft } from 'lucide-react'
import { useMemo, useRef, useState } from 'react'
import { Link } from 'react-router'
import type { DayItem, Task } from '@/api/client'
import { EmptyState, ErrorState, LoadingRows } from '@/components/StatusViews'
import { Button } from '@/components/ui/button'
import { EventList } from '@/features/agenda/EventList'
import { useAgenda } from '@/features/agenda/useAgenda'
import { PlanCard } from '@/features/dayplan/PlanCard'
import { FocusCard } from '@/features/focus/FocusCard'
import { FocusSheet } from '@/features/focus/FocusSheet'
import { useFocus } from '@/features/focus/useFocus'
import { RecallCard } from '@/features/learning/RecallCard'
import { AmountSheet } from '@/features/routine/AmountSheet'
import { EmptyRoutine } from '@/features/routine/EmptyRoutine'
import { HabitList } from '@/features/routine/HabitList'
import { ModeChips } from '@/features/routine/ModeChips'
import { NorthCard } from '@/features/routine/NorthCard'
import { NowCard } from '@/features/routine/NowCard'
import { useDay, useWeek } from '@/features/routine/useRoutine'
import { QuickAdd } from '@/features/tasks/QuickAdd'
import { TaskEditor } from '@/features/tasks/TaskEditor'
import { TaskRow } from '@/features/tasks/TaskRow'
import { useTasks, useToggleTask } from '@/features/tasks/useTasks'
import { groupTasks, todayISO } from '@/lib/dates'
import { useLinkRequest } from '@/lib/useLinkRequest'
import { useNow } from '@/lib/useNow'
import { SectionLink } from './SectionLink'
import { ThemeOfWeek } from './ThemeOfWeek'

/** O dia inteiro: a rotina, a agenda, as tarefas e o que ficou para lembrar. */
export function DayPage() {
  const now = useNow(60_000)
  const focus = useFocus().data ?? null
  const date = now.toLocaleDateString('pt-BR', { weekday: 'long', day: 'numeric', month: 'long' })

  return (
    <section className="flex flex-col gap-8">
      <header>
        <Button asChild variant="ghost" className="-ml-3 h-11 gap-1 px-3 text-muted-foreground">
          <Link to="/hoje" aria-label="Voltar para Meu dia">
            <ChevronLeft aria-hidden />
            Meu dia
          </Link>
        </Button>
        <h1 className="text-xl font-semibold tracking-tight">O dia todo</h1>
        <p className="text-sm text-muted-foreground first-letter:uppercase">{date}</p>
      </header>
      {/* Tela larga: a rotina à esquerda, o que tem dia e hora à direita. */}
      <div className="grid gap-8 @4xl:grid-cols-2 @4xl:gap-10">
        <div className="flex min-w-0 flex-col gap-8">
          {focus && <FocusCard focus={focus} />}
          <ThemeOfWeek />
          <Routine focusing={focus !== null} />
          <PlanCard today={todayISO(now)} />
        </div>
        <div className="flex min-w-0 flex-col gap-8">
          <TodayAgenda />
          <DueTasks />
          <RecallCard />
          <North />
        </div>
      </div>
    </section>
  )
}

function Routine({ focusing }: { focusing: boolean }) {
  const day = useDay(todayISO())
  const agenda = useAgenda(todayISO(), 2)
  const [open, setOpen] = useState<DayItem | null>(null)
  const [starting, setStarting] = useState<{ habit: number | null } | null>(null)
  useLinkRequest((params) => params.get('foco') && !focusing && setStarting({ habit: null }))
  if (day.isPending) return <LoadingRows rows={3} />
  if (day.isError) return <ErrorState message={day.error.message} onRetry={() => void day.refetch()} />
  const plan = day.data
  const timed = plan.items.filter((item) => item.habit_id !== null && item.unit === 'minutes')
  const habits = plan.items.filter((item) => item.habit_id !== null)

  return (
    <div className="flex flex-col gap-4">
      <ModeChips plan={plan} />
      {plan.items.length === 0 ? (
        <EmptyRoutine mode={plan.mode_name} />
      ) : (
        <NowCard
          plan={plan}
          events={agenda.data?.events.filter((event) => event.date === plan.date) ?? []}
          onFocus={focusing ? undefined : (habit) => setStarting({ habit })}
        />
      )}
      {habits.length > 0 && <HabitList items={habits} date={plan.date} onOpen={setOpen} />}
      <AmountSheet item={open} date={plan.date} onClose={() => setOpen(null)} />
      <FocusSheet open={starting !== null} items={timed} suggested={starting?.habit ?? null} onClose={() => setStarting(null)} />
    </div>
  )
}

function North() {
  const week = useWeek(todayISO())
  return week.data ? <NorthCard north={week.data.north} /> : null
}

function TodayAgenda() {
  const today = todayISO()
  const agenda = useAgenda(today, 2)
  const events = (agenda.data?.events ?? []).filter((event) => !event.skipped)
  const holidays = agenda.data?.holidays ?? []
  if (agenda.isError) return <ErrorState message={agenda.error.message} onRetry={() => void agenda.refetch()} />
  if (events.length + holidays.length === 0) return null
  return (
    <div>
      <SectionLink to="/agenda">Agenda</SectionLink>
      <EventList events={events} holidays={holidays} today={today} />
    </div>
  )
}

function DueTasks() {
  const tasks = useTasks()
  const toggle = useToggleTask()
  const [editing, setEditing] = useState<number | null>(null)
  const box = useRef<HTMLInputElement>(null)
  const today = todayISO()
  const due = useMemo<Task[]>(() => {
    const groups = groupTasks(tasks.data ?? [], today)
    return [...groups.overdue, ...groups.today]
  }, [tasks.data, today])

  return (
    <div>
      <SectionLink to="/tarefas">Tarefas de hoje</SectionLink>
      {tasks.isPending && <LoadingRows rows={2} />}
      {tasks.isError && <ErrorState message={tasks.error.message} onRetry={() => void tasks.refetch()} />}
      {tasks.data && due.length === 0 && <EmptyState title="Nada vence hoje.">Dia livre, por enquanto.</EmptyState>}
      {due.length > 0 && (
        <ul className="divide-y panel">
          {due.map((task) => (
            <TaskRow key={task.id} task={task} today={today} onToggle={toggle} onOpen={() => setEditing(task.id)} />
          ))}
        </ul>
      )}
      <div className="mt-3">
        <QuickAdd inputRef={box} day={today} shortcut={false} />
      </div>
      <TaskEditor id={editing} onClose={() => setEditing(null)} />
    </div>
  )
}
