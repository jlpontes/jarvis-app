import type { Overview } from '@/api/client'
import { formatMonth } from '@/lib/dates'
import { formatCents } from '@/lib/money'

/** Seis meses: o que entrou e o que saiu, lado a lado, e quanto da renda ficou. Com renda quase zero, a % não diz nada. */
export function MonthsChart({ months }: { months: Overview['months'] }) {
  const most = Math.max(...months.flatMap((m) => [m.income_cents, m.expense_cents]), 1)
  return (
    <figure className="panel p-4">
      <ol className="grid grid-cols-6 gap-2">
        {months.map((m) => (
          <li key={m.month} className="flex flex-col items-center gap-1.5 text-xs text-muted-foreground">
            <span className="font-medium text-foreground tabular-nums">{m.saved_percent === null || m.saved_percent < -100 ? '·' : `${m.saved_percent}%`}</span>
            <span aria-hidden className="flex h-20 w-full items-end justify-center gap-1">
              <span className="w-3 rounded-t bg-primary" style={{ height: `${(m.income_cents / most) * 100}%` }} />
              <span className="w-3 rounded-t bg-foreground/25" style={{ height: `${(m.expense_cents / most) * 100}%` }} />
            </span>
            <span aria-hidden>{formatMonth(m.month).slice(0, 3)}</span>
            <span className="sr-only">
              {formatMonth(m.month)}: entrou {formatCents(m.income_cents)}, saiu {formatCents(m.expense_cents)}
            </span>
          </li>
        ))}
      </ol>
      <figcaption className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
        <span className="flex items-center gap-1.5">
          <span aria-hidden className="size-2.5 rounded-sm bg-primary" /> entrou
        </span>
        <span className="flex items-center gap-1.5">
          <span aria-hidden className="size-2.5 rounded-sm bg-foreground/25" /> saiu
        </span>
        <span>% = parte da renda que ficou</span>
      </figcaption>
    </figure>
  )
}
