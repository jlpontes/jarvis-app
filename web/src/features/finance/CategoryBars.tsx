import type { Budget, MonthSummary } from '@/api/client'
import { formatCents } from '@/lib/money'

type Props = {
  categories: MonthSummary['categories']
  budgets?: Budget[]
  onOpen?: (category: string) => void
}

/** Gastos por categoria. Com limite, a barra mede o limite; sem limite, compara com o maior gasto. */
export function CategoryBars({ categories, budgets = [], onOpen }: Props) {
  const max = Math.max(...categories.map((c) => c.total_cents), 1)
  const unspent = budgets.filter((b) => !categories.some((c) => c.category === b.category))
  const rows = [...categories, ...unspent.map((b) => ({ category: b.category, total_cents: 0 }))]
  return (
    <ul className="flex flex-col gap-3">
      {rows.map(({ category, total_cents }) => {
        const limit = budgets.find((b) => b.category === category)?.limit_cents
        const share = Math.min(total_cents / (limit ?? max), 1)
        const content = (
          <>
            <span className="flex justify-between gap-3 text-sm">
              <span className="min-w-0 truncate first-letter:uppercase">{category}</span>
              <span className="shrink-0 tabular-nums">
                {formatCents(total_cents)}
                {limit !== undefined && <span className="text-muted-foreground"> de {formatCents(limit)}</span>}
              </span>
            </span>
            <span aria-hidden className="block h-1.5 overflow-hidden rounded-full bg-muted">
              <span className="block h-full rounded-full bg-primary" style={{ width: `${share * 100}%` }} />
            </span>
            {limit !== undefined && (
              <span className="text-xs text-muted-foreground tabular-nums">
                {total_cents > limit ? `${formatCents(total_cents - limit)} acima do limite` : `restam ${formatCents(limit - total_cents)}`}
              </span>
            )}
          </>
        )
        return (
          <li key={category}>
            {onOpen ? (
              <button
                type="button"
                aria-label={`Limite de ${category}`}
                onClick={() => onOpen(category)}
                className="flex w-full flex-col gap-1.5 rounded-md py-1 text-left"
              >
                {content}
              </button>
            ) : (
              <div className="flex flex-col gap-1.5">{content}</div>
            )}
          </li>
        )
      })}
    </ul>
  )
}
