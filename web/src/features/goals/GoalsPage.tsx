import { Plus } from 'lucide-react'
import { useState } from 'react'
import type { Goal } from '@/api/client'
import { FormSheet } from '@/components/FormSheet'
import { EmptyState, ErrorState, LoadingRows } from '@/components/StatusViews'
import { Button } from '@/components/ui/button'
import { formatFullDate } from '@/lib/dates'
import { askedId, useLinkRequest } from '@/lib/useLinkRequest'
import { GoalBar } from './GoalBar'
import { GoalForm } from './GoalForm'
import { GoalSheet } from './GoalSheet'
import { forecastText, leftText } from './text'
import { useGoals } from './useGoals'

export function GoalsPage() {
  const goals = useGoals()
  const [creating, setCreating] = useState(false)
  const [openId, setOpenId] = useState<number | null>(null)
  useLinkRequest((params) => {
    setOpenId(askedId(params))
    if (params.has('novo')) setCreating(true)
  })
  const open = goals.data?.filter((goal) => goal.done_on === null) ?? []
  const done = goals.data?.filter((goal) => goal.done_on !== null) ?? []

  return (
    <section className="flex flex-col gap-6">
      <header className="flex items-center justify-between gap-4">
        <h1 className="text-xl font-semibold tracking-tight">Metas</h1>
        <Button className="h-11 gap-1.5 px-4" onClick={() => setCreating(true)}>
          <Plus className="size-5" aria-hidden />
          Nova meta
        </Button>
      </header>
      {goals.isPending && <LoadingRows />}
      {goals.isError && <ErrorState message={goals.error.message} onRetry={() => void goals.refetch()} />}
      {goals.data && open.length === 0 && (
        <EmptyState title={done.length > 0 ? 'Nenhuma meta em andamento.' : 'Aonde você quer chegar?'}>
          Toque em Nova meta, ou diga ao Jarvis: “quero juntar 5 mil para a viagem até junho”.
        </EmptyState>
      )}
      {open.length > 0 && (
        <ul aria-label="Metas em andamento" className="grid items-start gap-4 @3xl:grid-cols-2">
          {open.map((goal) => (
            <li key={goal.id} className="min-w-0">
              <GoalCard goal={goal} onOpen={() => setOpenId(goal.id)} />
            </li>
          ))}
        </ul>
      )}
      {done.length > 0 && (
        <details className="panel">
          <summary className="flex min-h-12 cursor-pointer items-center px-4 text-sm font-medium">Concluídas ({done.length})</summary>
          <ul aria-label="Metas concluídas" className="divide-y border-t">
            {done.map((goal) => (
              <li key={goal.id}>
                <button
                  type="button"
                  onClick={() => setOpenId(goal.id)}
                  className="flex min-h-12 w-full items-center justify-between gap-3 px-4 py-2 text-left text-sm hover:bg-muted/50"
                >
                  <span className="min-w-0 break-words">{goal.title}</span>
                  <span className="shrink-0 text-xs text-muted-foreground tabular-nums">{goal.done_on && formatFullDate(goal.done_on)}</span>
                </button>
              </li>
            ))}
          </ul>
        </details>
      )}
      <FormSheet open={creating} onClose={() => setCreating(false)} title="Nova meta" description="O Jarvis mede pelo que você já registra nele.">
        <GoalForm goal={null} onDone={() => setCreating(false)} />
      </FormSheet>
      <GoalSheet goal={goals.data?.find((goal) => goal.id === openId) ?? null} onClose={() => setOpenId(null)} />
    </section>
  )
}

function GoalCard({ goal, onOpen }: { goal: Goal; onOpen: () => void }) {
  const next = goal.steps.find((step) => !step.done)
  const facts = [
    goal.reached && goal.measure !== 'steps' && 'Você chegou lá.',
    leftText(goal),
    goal.due && `Prazo: ${formatFullDate(goal.due)}`,
    goal.needed_text && `${goal.needed_text} por mês para chegar no prazo`,
    next && `Próximo passo: ${next.title}`,
  ].filter(Boolean)
  const ahead = forecastText(goal)
  return (
    <button
      type="button"
      onClick={onOpen}
      className="flex w-full flex-col gap-3 panel p-4 text-left outline-none hover:bg-muted/50 focus-visible:ring-2 focus-visible:ring-ring"
    >
      <GoalBar goal={goal} />
      {facts.length > 0 && (
        <span className="flex flex-col gap-0.5 text-xs text-muted-foreground tabular-nums">
          {facts.map((fact) => (
            <span key={String(fact)} className="break-words">
              {fact}
            </span>
          ))}
        </span>
      )}
      {ahead && <span className="w-full rounded-lg border border-dashed px-3 py-2 text-xs text-muted-foreground">{ahead}</span>}
    </button>
  )
}
