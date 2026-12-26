import { ChevronRight } from 'lucide-react'
import { useMemo, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router'
import type { DayItem, Task } from '@/api/client'
import { EmptyState, ErrorState, LoadingRows } from '@/components/StatusViews'
import { EventList } from '@/features/agenda/EventList'
import { useAgenda } from '@/features/agenda/useAgenda'
import { AskBox } from '@/features/assistant/AskBox'
import { useAssistant } from '@/features/assistant/useAssistant'
import { Bills } from '@/features/finance/Bills'
import { CategoryBars } from '@/features/finance/CategoryBars'
import { useMonthSummary } from '@/features/finance/useFinance'
import { useOpenBills } from '@/features/finance/usePlanning'
import { PlanCard } from '@/features/dayplan/PlanCard'
import { FocusCard } from '@/features/focus/FocusCard'
import { FocusSheet } from '@/features/focus/FocusSheet'
import { useFocus } from '@/features/focus/useFocus'
import { NoticesSheet } from '@/features/notices/NoticesSheet'
import { RecallCard } from '@/features/learning/RecallCard'
import { RitualCards } from '@/features/review/RitualCards'
import { AmountSheet } from '@/features/routine/AmountSheet'
import { EmptyRoutine } from '@/features/routine/EmptyRoutine'
import { HabitList } from '@/features/routine/HabitList'
import { ModeChips } from '@/features/routine/ModeChips'
import { NorthCard } from '@/features/routine/NorthCard'
import { NowCard } from '@/features/routine/NowCard'
import { useDay, useWeek } from '@/features/routine/useRoutine'
import { SetupCard } from '@/features/setup/SetupCard'
import { Suggestions } from '@/features/suggestions/Suggestions'
import { QuickAdd } from '@/features/tasks/QuickAdd'
import { TaskEditor } from '@/features/tasks/TaskEditor'
import { TaskRow } from '@/features/tasks/TaskRow'
import { useTasks, useToggleTask } from '@/features/tasks/useTasks'
import { formatMonth, groupTasks, todayISO } from '@/lib/dates'
import { formatCents } from '@/lib/money'
import { useLinkRequest } from '@/lib/useLinkRequest'
import { useNow } from '@/lib/useNow'

function greeting(hour: number): string {
  if (hour >= 5 && hour < 12) return 'Bom dia.'
  if (hour >= 12 && hour < 18) return 'Boa tarde.'
  return 'Boa noite.'
}

export function TodayPage() {
  const navigate = useNavigate()
  const assistant = useAssistant()
  const now = useNow(60_000)
  const focus = useFocus().data ?? null
  const date = now.toLocaleDateString('pt-BR', { weekday: 'long', day: 'numeric', month: 'long' })

  return (
    <section className="flex flex-col gap-8">
      <header className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">{greeting(now.getHours())}</h1>
          <p className="text-sm text-muted-foreground first-letter:uppercase">{date}</p>
        </div>
        <NoticesSheet />
      </header>
      {/* Tela larga: o dia à esquerda, o que vem e o resto à direita. */}
      <div className="grid gap-8 xl:grid-cols-2 xl:gap-10">
        <div className="flex min-w-0 flex-col gap-8">
          {/* Uma coisa só: as sugestões esperam o foco acabar. */}
          {focus ? (
            <FocusCard focus={focus} />
          ) : (
            <>
              <SetupCard />
              <Suggestions />
            </>
          )}
          {/* Só escondido: o que a pessoa já escreveu sobre o dia não se perde. */}
          <div className={focus ? 'hidden' : 'contents'}>
            <RitualCards hour={now.getHours()} />
          </div>
          <Routine focusing={focus !== null} />
          <PlanCard today={todayISO(now)} />
          {assistant.data?.enabled !== false && <AskBox onSent={() => void navigate('/conversa')} />}
        </div>
        <div className="flex min-w-0 flex-col gap-8">
          <TodayAgenda />
          <DueTasks />
          <RecallCard />
          <North />
          <MonthMoney />
        </div>
      </div>
    </section>
  )
}

function SectionLink({ to, children }: { to: string; children: string }) {
  return (
    <Link
      to={to}
      className="mb-0.5 -mt-1.5 inline-flex h-11 items-center gap-1 rounded-md text-xs font-semibold tracking-wider text-muted-foreground uppercase hover:text-foreground"
    >
      {children}
      <ChevronRight className="size-4" aria-hidden />
    </Link>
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
        <ul className="divide-y rounded-[var(--radius)] border bg-card">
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

function MonthMoney() {
  const month = todayISO().slice(0, 7)
  const summary = useMonthSummary(month)
  const bills = useOpenBills()
  return (
    <div>
      <SectionLink to="/financas">{`Dinheiro em ${formatMonth(month).split(' ')[0]}`}</SectionLink>
      {bills.data && bills.data.length > 0 && (
        <div className="mb-3">
          <Bills bills={bills.data} today={todayISO()} label="Contas a pagar" />
        </div>
      )}
      {summary.isPending && <LoadingRows rows={1} />}
      {summary.isError && <ErrorState message={summary.error.message} onRetry={() => void summary.refetch()} />}
      {summary.data && (
        <div className="flex flex-col gap-4 rounded-[var(--radius)] border bg-card p-4">
          <p className="flex items-baseline justify-between gap-3">
            <span className="text-sm text-muted-foreground">Gastos até agora</span>
            <span className="text-lg font-semibold tabular-nums">{formatCents(summary.data.expense_cents)}</span>
          </p>
          {summary.data.categories.length > 0 && <CategoryBars categories={summary.data.categories.slice(0, 3)} />}
        </div>
      )}
    </div>
  )
}
