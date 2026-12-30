import { useState } from 'react'
import type { Overview } from '@/api/client'
import { formatMonth } from '@/lib/dates'
import { formatCents } from '@/lib/money'
import { cn } from '@/lib/utils'

type Month = Overview['months'][number]
/** `open`: o mês que a tela já mostra, para não oferecer o caminho até ele mesmo. */
type Props = { months: Month[]; open?: string; onOpen?: (month: string) => void }

/** Com renda quase zero, a % não diz nada. */
const saved = (m: Month) => (m.saved_percent === null || m.saved_percent < -100 ? '·' : `${m.saved_percent}%`)

/** Seis meses: o que entrou e o que saiu, lado a lado. Tocar num mês mostra os valores dele. */
export function MonthsChart({ months, open, onOpen }: Props) {
  const [picked, setPicked] = useState<string | null>(null)
  const most = Math.max(...months.flatMap((m) => [m.income_cents, m.expense_cents]), 1)
  const month = months.find((m) => m.month === picked) ?? months.at(-1)
  return (
    <figure className="panel p-4">
      <ol className="grid grid-cols-6 gap-1">
        {months.map((m) => (
          <li key={m.month}>
            <button
              type="button"
              aria-pressed={m === month}
              aria-label={`${formatMonth(m.month)}: entrou ${formatCents(m.income_cents)}, saiu ${formatCents(m.expense_cents)}`}
              onClick={() => setPicked(m.month)}
              className={cn(
                'flex w-full flex-col items-center gap-1.5 rounded-lg py-2 text-xs text-muted-foreground transition-colors hover:bg-muted/60',
                m === month && 'bg-accent text-accent-foreground hover:bg-accent',
              )}
            >
              <span className="font-medium tabular-nums">{saved(m)}</span>
              <span aria-hidden className="flex h-20 w-full items-end justify-center gap-1">
                <span className="w-3 rounded-t bg-chart-1" style={{ height: `${(m.income_cents / most) * 100}%` }} />
                <span className="w-3 rounded-t bg-foreground/30" style={{ height: `${(m.expense_cents / most) * 100}%` }} />
              </span>
              <span aria-hidden>{formatMonth(m.month).slice(0, 3)}</span>
            </button>
          </li>
        ))}
      </ol>
      <figcaption className="mt-3 flex flex-col gap-1 border-t pt-3 text-sm">
        {month && (
          <span aria-live="polite" className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
            <span className="font-medium first-letter:uppercase">{formatMonth(month.month)}</span>
            {onOpen && month.month !== open && (
              <button type="button" onClick={() => onOpen(month.month)} className="-my-2 py-2 text-sm font-medium text-primary underline-offset-4 hover:underline">
                Abrir o mês
              </button>
            )}
            <span className="flex w-full flex-wrap gap-x-5 gap-y-1 tabular-nums">
              <span className="flex items-center gap-1.5">
                <span aria-hidden className="size-2.5 rounded-sm bg-chart-1" /> entrou {formatCents(month.income_cents)}
              </span>
              <span className="flex items-center gap-1.5">
                <span aria-hidden className="size-2.5 rounded-sm bg-foreground/30" /> saiu {formatCents(month.expense_cents)}
              </span>
            </span>
          </span>
        )}
        <span className="text-xs text-muted-foreground">A % é a parte da renda que ficou.</span>
      </figcaption>
    </figure>
  )
}
