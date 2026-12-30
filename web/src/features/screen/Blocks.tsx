import { useState, type ReactNode } from 'react'
import { Link } from 'react-router'
import type { Block, DayItem } from '@/api/client'
import { ErrorState, LoadingRows } from '@/components/StatusViews'
import { EventList } from '@/features/agenda/EventList'
import { useAgenda } from '@/features/agenda/useAgenda'
import { CategoryBars } from '@/features/finance/CategoryBars'
import { FreedomCard } from '@/features/finance/FreedomCard'
import { MonthsChart } from '@/features/finance/MonthsChart'
import { useMonthSummary } from '@/features/finance/useFinance'
import { useOverview } from '@/features/finance/usePlanning'
import { GoalBar } from '@/features/goals/GoalBar'
import { useGoals } from '@/features/goals/useGoals'
import { useInvestments } from '@/features/investments/useInvestments'
import { RecallCard } from '@/features/learning/RecallCard'
import { useRecall } from '@/features/learning/useLearning'
import { AmountSheet } from '@/features/routine/AmountSheet'
import { HabitList } from '@/features/routine/HabitList'
import { NorthCard } from '@/features/routine/NorthCard'
import { useDay, useWeek } from '@/features/routine/useRoutine'
import { SectionLink } from '@/features/today/SectionLink'
import { todayISO } from '@/lib/dates'
import { formatCents } from '@/lib/money'
import { useBlocks } from './useScreen'

/** Os blocos escolhidos em Personalizar, na ordem da pessoa. */
export function Blocks() {
  const blocks = useBlocks()
  if (blocks.isError) return <ErrorState message={blocks.error.message} onRetry={() => void blocks.refetch()} />
  if (!blocks.data?.length) return null
  return (
    <div className="grid items-start gap-7 @4xl:grid-cols-2 @4xl:gap-10">
      {blocks.data.map((block) => {
        const View = VIEWS[block]
        return (
          <div key={block} className="min-w-0">
            <View />
          </div>
        )
      })}
    </div>
  )
}

const VIEWS: Record<Block, () => ReactNode> = {
  habits: Habits,
  agenda: Week,
  north: North,
  recall: Recall,
  categories: Categories,
  months: Months,
  investments: Investments,
  freedom: Freedom,
  goals: Goals,
}

type Query<T> = { data?: T; error: Error | null; isPending: boolean; refetch: () => unknown }

/** O mesmo cuidado em todo bloco: esperando, erro com “Tentar de novo”, ou o conteúdo. */
function show<T>(query: Query<T>, content: (data: T) => ReactNode): ReactNode {
  if (query.error) return <ErrorState message={query.error.message} onRetry={() => void query.refetch()} />
  if (query.isPending || query.data === undefined) return <LoadingRows rows={2} />
  return content(query.data)
}

/** Quem escolheu o bloco precisa saber por que ele está vazio. */
function Nothing({ children }: { children: string }) {
  return <p className="rounded-[var(--radius)] border border-dashed p-4 text-sm text-muted-foreground">{children}</p>
}

function Habits() {
  const today = todayISO()
  const [open, setOpen] = useState<DayItem | null>(null)
  return (
    <>
      <SectionLink to="/rotina">Hábitos de hoje</SectionLink>
      {show(useDay(today), (plan) => {
        const habits = plan.items.filter((item) => item.habit_id !== null)
        return habits.length > 0 ? <HabitList items={habits} date={plan.date} onOpen={setOpen} /> : <Nothing>Nenhum hábito no modo de hoje.</Nothing>
      })}
      <AmountSheet item={open} date={today} onClose={() => setOpen(null)} />
    </>
  )
}

function Week() {
  const today = todayISO()
  return (
    <>
      <SectionLink to="/agenda">Próximos dias</SectionLink>
      {show(useAgenda(today, 7), ({ events, holidays }) => {
        const coming = events.filter((event) => !event.skipped)
        return coming.length + holidays.length > 0 ? <EventList events={coming} holidays={holidays} today={today} /> : <Nothing>Nada marcado nesta semana.</Nothing>
      })}
    </>
  )
}

function North() {
  return show(useWeek(todayISO()), ({ north }) =>
    north.text || north.total_minutes > 0 ? <NorthCard north={north} /> : <Nothing>Escreva seu Norte em Rotina → Ajustes.</Nothing>,
  )
}

function Recall() {
  return show(useRecall(), (note) => (note ? <RecallCard /> : <Nothing>Nada para relembrar hoje.</Nothing>))
}

function Categories() {
  return (
    <>
      <SectionLink to="/financas">Onde o dinheiro foi</SectionLink>
      {show(useMonthSummary(todayISO().slice(0, 7)), ({ categories }) =>
        categories.length > 0 ? (
          <div className="panel p-4">
            <CategoryBars categories={categories.slice(0, 5)} />
          </div>
        ) : (
          <Nothing>Nenhum gasto neste mês.</Nothing>
        ),
      )}
    </>
  )
}

function Months() {
  return (
    <>
      <SectionLink to="/mes">Seis meses</SectionLink>
      {show(useOverview(todayISO().slice(0, 7)), ({ months }) =>
        months.some((m) => m.income_cents + m.expense_cents > 0) ? <MonthsChart months={months} /> : <Nothing>Ainda sem lançamentos para comparar.</Nothing>,
      )}
    </>
  )
}

function Investments() {
  return show(useInvestments(), ({ investments, total_cents }) =>
    investments.length > 0 ? (
      <Link to="/investimentos" className="block panel p-4 hover:bg-muted/50">
        <span className="block text-sm text-muted-foreground">Investido hoje{investments.some((i) => i.estimated) && ', com estimativa'}</span>
        <span className="block text-xl font-semibold tracking-tight tabular-nums">{formatCents(total_cents)}</span>
      </Link>
    ) : (
      <Nothing>Nenhum investimento cadastrado.</Nothing>
    ),
  )
}

function Freedom() {
  return show(useOverview(todayISO().slice(0, 7)), ({ freedom }) => <FreedomCard freedom={freedom} />)
}

function Goals() {
  return (
    <>
      <SectionLink to="/metas">Metas</SectionLink>
      {show(useGoals(), (goals) => {
        const open = goals.filter((goal) => goal.done_on === null)
        return open.length > 0 ? (
          <ul className="divide-y panel">
            {open.slice(0, 5).map((goal) => (
              <li key={goal.id}>
                <Link to={`/metas?abrir=${goal.id}`} className="block px-4 py-3 hover:bg-muted/50">
                  <GoalBar goal={goal} />
                </Link>
              </li>
            ))}
          </ul>
        ) : (
          <Nothing>Nenhuma meta em andamento.</Nothing>
        )
      })}
    </>
  )
}
