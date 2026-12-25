import type { MonthSummary } from '@/api/client'
import { formatCents } from '@/lib/money'

/** Gastos por categoria: nome e valor escritos, barra proporcional ao maior. */
export function CategoryBars({ categories }: { categories: MonthSummary['categories'] }) {
  const max = Math.max(...categories.map((c) => c.total_cents), 1)
  return (
    <ul className="flex flex-col gap-3">
      {categories.map(({ category, total_cents }) => (
        <li key={category} className="flex flex-col gap-1.5">
          <div className="flex justify-between gap-3 text-sm">
            <span className="min-w-0 truncate first-letter:uppercase">{category}</span>
            <span className="shrink-0 tabular-nums">{formatCents(total_cents)}</span>
          </div>
          <div aria-hidden className="h-1.5 overflow-hidden rounded-full bg-muted">
            <div className="h-full rounded-full bg-primary" style={{ width: `${(total_cents / max) * 100}%` }} />
          </div>
        </li>
      ))}
    </ul>
  )
}
