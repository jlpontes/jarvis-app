import { useEffect, useState } from 'react'
import type { DayPlan } from '@/api/client'
import { clockOf } from '@/lib/dates'
import { nowAndNext } from './day'
import { ProgressRing } from './ProgressRing'

function useClock(): string {
  const [clock, setClock] = useState(() => clockOf(new Date()))
  useEffect(() => {
    const timer = window.setInterval(() => setClock(clockOf(new Date())), 10_000)
    return () => window.clearInterval(timer)
  }, [])
  return clock
}

/** O dia em 3 segundos: o que é agora, o que vem depois e quanto já foi. */
export function NowCard({ plan }: { plan: DayPlan }) {
  const clock = useClock()
  const { current, next } = nowAndNext(plan.items, clock)
  const complete = plan.expected > 0 && plan.kept >= plan.expected

  const title = current?.title ?? (next ? `Livre até ${next.start_time}` : complete ? 'Dia completo' : 'Tempo livre')
  const until = current?.end_time ? `até ${current.end_time}` : null
  const after = next ? `Depois: ${next.title}, ${next.start_time}` : null

  return (
    <section
      aria-label="Agora"
      className="flex items-center justify-between gap-4 rounded-2xl border bg-gradient-to-br from-accent to-card p-5"
    >
      <div className="min-w-0">
        <p className="text-xs font-semibold tracking-wider text-accent-foreground uppercase">Agora</p>
        <p className="mt-1 text-lg font-semibold tracking-tight text-balance break-words">
          {title} {until && <span className="text-base font-normal text-muted-foreground tabular-nums">{until}</span>}
        </p>
        {after && <p className="mt-0.5 text-sm text-muted-foreground tabular-nums">{after}</p>}
      </div>
      {plan.expected > 0 && (
        <div className="flex shrink-0 flex-col items-center gap-1">
          <ProgressRing value={plan.kept / plan.expected} done={complete} className="size-12" />
          <p className="text-xs text-muted-foreground tabular-nums">
            {plan.kept} de {plan.expected}
            <span className="sr-only"> hábitos mantidos hoje</span>
          </p>
        </div>
      )}
    </section>
  )
}
