import { ChevronLeft, ChevronRight, Plus } from 'lucide-react'
import { useState } from 'react'
import type { MonthSummary, Transaction } from '@/api/client'
import { EmptyState, ErrorState, LoadingRows } from '@/components/StatusViews'
import { Button } from '@/components/ui/button'
import { addMonths, formatDue, formatMonth, todayISO } from '@/lib/dates'
import { formatCents } from '@/lib/money'
import { cn } from '@/lib/utils'
import { CategoryBars } from './CategoryBars'
import { TransactionSheet, type SheetTarget } from './TransactionSheet'
import { useMonthSummary, useTransactions } from './useFinance'

export function FinancePage() {
  const today = todayISO()
  const [month, setMonth] = useState(today.slice(0, 7))
  const [target, setTarget] = useState<SheetTarget>(null)
  const summary = useMonthSummary(month)
  const items = useTransactions(month)
  const error = summary.error ?? items.error

  return (
    <section className="flex flex-col gap-6">
      <header className="flex items-center justify-between gap-4">
        <h1 className="text-xl font-semibold tracking-tight">Finanças</h1>
        <Button className="h-11 gap-1.5 px-4" onClick={() => setTarget('new')}>
          <Plus className="size-5" aria-hidden />
          Lançar
        </Button>
      </header>

      <div className="flex items-center justify-between">
        <Button variant="ghost" size="icon" className="size-11" aria-label="Mês anterior" onClick={() => setMonth(addMonths(month, -1))}>
          <ChevronLeft aria-hidden />
        </Button>
        <h2 aria-live="polite" className="text-base font-medium first-letter:uppercase">
          {formatMonth(month)}
        </h2>
        <Button variant="ghost" size="icon" className="size-11" aria-label="Próximo mês" onClick={() => setMonth(addMonths(month, 1))}>
          <ChevronRight aria-hidden />
        </Button>
      </div>

      {error && (
        <ErrorState
          message={error.message}
          onRetry={() => {
            void summary.refetch()
            void items.refetch()
          }}
        />
      )}
      {!error && (summary.isPending || items.isPending) && <LoadingRows />}

      {summary.data && items.data && (
        <>
          <Totals summary={summary.data} />
          {items.data.length === 0 ? (
            <EmptyState title="Nada lançado neste mês.">
              Toque em Lançar, ou diga ao Jarvis: “gastei 32,50 no almoço”.
            </EmptyState>
          ) : (
            <>
              {summary.data.categories.length > 0 && (
                <div className="flex flex-col gap-3">
                  <h2 className="text-xs font-semibold tracking-wider text-muted-foreground uppercase">Gastos por categoria</h2>
                  <CategoryBars categories={summary.data.categories} />
                </div>
              )}
              <div>
                <h2 id="tx-list" className="mb-2 text-xs font-semibold tracking-wider text-muted-foreground uppercase">
                  Lançamentos · {items.data.length}
                </h2>
                <ul aria-labelledby="tx-list" className="divide-y rounded-[var(--radius)] border bg-card">
                  {items.data.map((item) => (
                    <Row key={item.id} item={item} today={today} onOpen={() => setTarget(item)} />
                  ))}
                </ul>
              </div>
            </>
          )}
        </>
      )}

      <TransactionSheet target={target} onClose={() => setTarget(null)} />
    </section>
  )
}

function Totals({ summary }: { summary: MonthSummary }) {
  const small = [
    { label: 'Receitas', cents: summary.income_cents },
    { label: 'Gastos', cents: summary.expense_cents },
  ]
  return (
    <dl className="grid grid-cols-2 gap-x-4 gap-y-3 rounded-[var(--radius)] border bg-card p-4">
      <div className="col-span-2">
        <dt className="text-xs text-muted-foreground">Saldo do mês</dt>
        <dd className={cn('text-xl font-semibold tracking-tight tabular-nums', summary.balance_cents < 0 && 'text-destructive')}>
          {formatCents(summary.balance_cents)}
        </dd>
      </div>
      {small.map(({ label, cents }) => (
        <div key={label}>
          <dt className="text-xs text-muted-foreground">{label}</dt>
          <dd className="text-base font-medium tabular-nums">{formatCents(cents)}</dd>
        </div>
      ))}
    </dl>
  )
}

function Row({ item, today, onOpen }: { item: Transaction; today: string; onOpen: () => void }) {
  const income = item.kind === 'income'
  return (
    <li>
      <button
        type="button"
        onClick={onOpen}
        className="flex min-h-14 w-full items-center gap-3 rounded-md px-4 py-2 text-left outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        <span className="min-w-0 flex-1">
          <span className="block text-sm break-words">{item.description}</span>
          <span className="block text-xs text-muted-foreground">
            {item.category} · {formatDue(item.date, today)}
          </span>
        </span>
        <span className={cn('shrink-0 text-sm font-medium tabular-nums', income && 'text-primary')}>
          {income ? '+' : '−'} {formatCents(item.amount_cents)}
        </span>
      </button>
    </li>
  )
}
