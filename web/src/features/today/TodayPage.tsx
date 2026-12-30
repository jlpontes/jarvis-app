import { ChevronRight } from 'lucide-react'
import { lazy, Suspense, useMemo, useState } from 'react'
import { Link } from 'react-router'
import type { AgendaEvent, DayItem, Task } from '@/api/client'
import { ErrorState, LoadingRows } from '@/components/StatusViews'
import { eventHours } from '@/features/agenda/EventList'
import { useAgenda } from '@/features/agenda/useAgenda'
import { AskBox } from '@/features/assistant/AskBox'
import { useDock } from '@/features/assistant/dock'
import { useAssistant } from '@/features/assistant/useAssistant'
import { MoneyGlance } from '@/features/finance/MoneyGlance'
import { useOpenBills } from '@/features/finance/usePlanning'
import { FocusCard } from '@/features/focus/FocusCard'
import { useFocus } from '@/features/focus/useFocus'
import { EVENING, LATE, RitualCards } from '@/features/review/RitualCards'
import { AmountSheet } from '@/features/routine/AmountSheet'
import { EmptyRoutine } from '@/features/routine/EmptyRoutine'
import { HabitRow } from '@/features/routine/HabitList'
import { NowCard } from '@/features/routine/NowCard'
import { useDay } from '@/features/routine/useRoutine'
import { Customize } from '@/features/screen/Customize'
import { SetupCard } from '@/features/setup/SetupCard'
import { Suggestions } from '@/features/suggestions/Suggestions'
import { useSuggestions } from '@/features/suggestions/useSuggestions'
import { TaskEditor } from '@/features/tasks/TaskEditor'
import { TaskRow } from '@/features/tasks/TaskRow'
import { useTasks, useToggleTask } from '@/features/tasks/useTasks'
import { clockOf, groupTasks, todayISO } from '@/lib/dates'
import { useNow } from '@/lib/useNow'
import { dayInWords, openLines, type Line } from './next'
import { SectionLink } from './SectionLink'

/** À parte: quem não escolheu nenhum bloco não carrega o código deles antes da hora. */
const Blocks = lazy(async () => ({ default: (await import('@/features/screen/Blocks')).Blocks }))

function greeting(hour: number): string {
  if (hour >= 5 && hour < 12) return 'Bom dia.'
  if (hour >= 12 && hour < 18) return 'Boa tarde.'
  return 'Boa noite.'
}

/** Quantas linhas do dia cabem aqui. O resto está em “Ver o dia todo”. */
const SHOWN = 3

/** Meu dia: a saudação, o Jarvis, o que importa agora e o dinheiro. O resto fica a um toque. */
export function TodayPage() {
  const now = useNow(60_000)
  const today = todayISO(now)
  const tasks = useTasks()
  const agenda = useAgenda(today, 2)
  const bills = useOpenBills()
  const due = useMemo<Task[]>(() => {
    const groups = groupTasks(tasks.data ?? [], today)
    return [...groups.overdue, ...groups.today]
  }, [tasks.data, today])
  const events = (agenda.data?.events ?? []).filter((event) => event.date === today)
  const date = now.toLocaleDateString('pt-BR', { weekday: 'long', day: 'numeric', month: 'long' })

  return (
    <section className="flex flex-col gap-7">
      <header>
        <h1 className="text-xl font-semibold tracking-tight">{greeting(now.getHours())}</h1>
        <p className="text-sm text-muted-foreground">
          <span className="inline-block first-letter:uppercase">{date}.</span>{' '}
          {tasks.data && agenda.data && bills.data && dayInWords(events.filter((event) => !event.skipped).length, due.length, bills.data.length)}
        </p>
      </header>
      <Ask />
      <OneThing hour={now.getHours()} />
      {/* Tela larga: o dia à esquerda, o dinheiro à direita. */}
      <div className="grid gap-7 @4xl:grid-cols-2 @4xl:gap-10">
        <div className="min-w-0">
          <SectionLink to="/dia">Meu dia</SectionLink>
          <Day today={today} clock={clockOf(now)} due={due} events={events} failed={[tasks, agenda].find((query) => query.isError)} />
        </div>
        <div className="min-w-0">
          <SectionLink to="/financas">Dinheiro</SectionLink>
          <MoneyGlance />
        </div>
      </div>
      <Suspense>
        <Blocks />
      </Suspense>
      <Customize />
    </section>
  )
}

/** Com a conversa aberta, a caixa está nela: existe uma só. */
function Ask() {
  const assistant = useAssistant()
  const dock = useDock()
  if (assistant.data?.enabled === false) return null
  if (!dock.open) return <AskBox onSent={() => dock.show()} />
  return (
    <button
      type="button"
      onClick={() => dock.show('write')}
      className="flex min-h-[3.625rem] items-center rounded-2xl border border-dashed px-5 text-left text-sm text-muted-foreground hover:text-foreground"
    >
      A conversa está aberta.
    </button>
  )
}

/** Um recado por vez: o foco em andamento, o ritual da hora, uma sugestão ou o próximo passo. */
function OneThing({ hour }: { hour: number }) {
  const focus = useFocus().data ?? null
  const suggestions = useSuggestions()
  const late = hour >= LATE
  const suggesting = !focus && !late && (suggestions.data?.length ?? 0) > 0
  return (
    <div className="contents">
      {focus && <FocusCard focus={focus} />}
      {suggesting && <Suggestions />}
      {!focus && !suggesting && suggestions.isFetched && hour < EVENING && <SetupCard />}
      {/* Só escondido: o que a pessoa já escreveu sobre o dia não se perde. */}
      <div className={focus ? 'hidden' : 'contents'}>
        <RitualCards hour={hour} />
      </div>
    </div>
  )
}

type DayProps = {
  today: string
  clock: string
  due: Task[]
  events: AgendaEvent[]
  failed?: { error: Error | null; refetch: () => unknown }
}

function Day({ today, clock, due, events, failed }: DayProps) {
  const day = useDay(today)
  const [open, setOpen] = useState<DayItem | null>(null)
  const [editing, setEditing] = useState<number | null>(null)
  if (day.isError) return <ErrorState message={day.error.message} onRetry={() => void day.refetch()} />
  if (failed?.error) return <ErrorState message={failed.error.message} onRetry={() => void failed.refetch()} />
  if (day.isPending) return <LoadingRows rows={3} />
  const plan = day.data
  const lines = openLines({ tasks: due, events, items: plan.items, clock })
  const more = lines.length - SHOWN

  return (
    <div className="flex flex-col gap-3">
      {plan.items.length === 0 ? <EmptyRoutine mode={plan.mode_name} /> : <NowCard plan={plan} events={events} />}
      <div className="panel">
        {lines.length > 0 && (
          <ul aria-label="A seguir" className="divide-y border-b">
            {lines.slice(0, SHOWN).map((line) => (
              <Row key={line.key} line={line} today={today} onHabit={setOpen} onTask={setEditing} />
            ))}
          </ul>
        )}
        <Link to="/dia" className="flex min-h-12 items-center justify-between gap-3 rounded-[var(--radius)] px-4 text-sm font-medium text-primary hover:bg-muted/50">
          Ver o dia todo
          <span className="flex items-center gap-1 text-xs font-normal text-muted-foreground tabular-nums">
            {more > 0 && `mais ${more}`}
            <ChevronRight className="size-4" aria-hidden />
          </span>
        </Link>
      </div>
      <AmountSheet item={open} date={plan.date} onClose={() => setOpen(null)} />
      <TaskEditor id={editing} onClose={() => setEditing(null)} />
    </div>
  )
}

type RowProps = { line: Line; today: string; onHabit: (item: DayItem) => void; onTask: (id: number) => void }

function Row({ line, today, onHabit, onTask }: RowProps) {
  const toggle = useToggleTask()
  if (line.kind === 'task') return <TaskRow task={line.task} today={today} onToggle={toggle} onOpen={() => onTask(line.task.id)} />
  if (line.kind === 'habit') return <HabitRow item={line.item} date={today} onOpen={onHabit} />
  return (
    <li>
      <Link to="/agenda" className="flex min-h-12 items-center gap-4 px-4 py-2 text-sm hover:bg-muted/50">
        <span className="shrink-0 text-muted-foreground tabular-nums">{eventHours(line.event)}</span>
        <span className="min-w-0 flex-1 break-words">{line.event.title}</span>
      </Link>
    </li>
  )
}
