import type { Goal } from '@/api/client'
import { progressText } from './text'

/** O nome, quanto já andou e a barra. Sem nada para medir, não há barra. */
export function GoalBar({ goal }: { goal: Goal }) {
  return (
    <span className="flex w-full flex-col gap-1.5">
      <span className="flex items-baseline justify-between gap-3">
        <span className="min-w-0 text-sm font-medium break-words">{goal.title}</span>
        {goal.percent !== null && <span className="shrink-0 text-sm font-semibold tabular-nums">{goal.percent}%</span>}
      </span>
      {goal.percent !== null && (
        <span aria-hidden className="block h-1.5 overflow-hidden rounded-full bg-muted">
          <span className="block h-full rounded-full bg-primary" style={{ width: `${goal.percent}%` }} />
        </span>
      )}
      <span className="text-xs text-muted-foreground tabular-nums">
        {progressText(goal)}
        {goal.estimated && ', com estimativa'}
      </span>
    </span>
  )
}
