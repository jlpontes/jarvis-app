import { ChevronLeft, Search } from 'lucide-react'
import { useDeferredValue, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import type { Spending, Transaction } from '@/api/client'
import { EmptyState, ErrorState, LoadingRows } from '@/components/StatusViews'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group'
import { addMonths, formatMonth, todayISO } from '@/lib/dates'
import { formatCents } from '@/lib/money'
import { cn } from '@/lib/utils'
import { TransactionRow } from './TransactionRow'
import { TransactionSheet } from './TransactionSheet'
import { useSpending } from './useFinance'

const HEADING = 'mb-3 text-xs font-semibold tracking-wider text-muted-foreground uppercase'
const PERIODS = [
  { value: '3', label: '3 meses' },
  { value: '12', label: '12 meses' },
  { value: 'ano', label: 'Este ano' },
]

/** "Quanto gastei com isso?", em vários meses. O texto fica no endereço: voltar não perde a busca. */
export function SpendingPage() {
  const [params, setParams] = useSearchParams()
  const [editing, setEditing] = useState<Transaction | null>(null)
  const today = todayISO()
  const end = today.slice(0, 7)
  const text = params.get('texto') ?? ''
  const period = PERIODS.find((p) => p.value === params.get('periodo'))?.value ?? '12'
  const start = period === 'ano' ? `${end.slice(0, 4)}-01` : addMonths(end, 1 - Number(period))
  const found = useSpending(useDeferredValue(text.trim()), start, end)
  const data = found.data
  const put = (name: string, value: string) =>
    setParams(
      (now) => {
        const next = new URLSearchParams(now)
        if (value) next.set(name, value)
        else next.delete(name)
        return next
      },
      { replace: true },
    )

  return (
    <section className="flex flex-col gap-6">
      <header className="flex items-center gap-1">
        <Button asChild variant="ghost" size="icon" className="-ml-3 size-11">
          <Link to="/financas" aria-label="Voltar para Finanças">
            <ChevronLeft className="size-5" aria-hidden />
          </Link>
        </Button>
        <h1 className="text-xl font-semibold tracking-tight">Procurar gastos</h1>
      </header>
      <div className="flex flex-col gap-3 sm:flex-row">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden />
          <Input
            type="search"
            aria-label="Lugar ou categoria"
            placeholder="Lugar ou categoria: iFood, farmácia, lazer"
            maxLength={100}
            value={text}
            onChange={(e) => put('texto', e.target.value)}
            className="h-11 pl-9"
          />
        </div>
        <ToggleGroup
          type="single"
          variant="outline"
          spacing={0}
          aria-label="Período"
          value={period}
          onValueChange={(value) => value && put('periodo', value)}
          className="w-full sm:w-auto"
        >
          {PERIODS.map((p) => (
            <ToggleGroupItem key={p.value} value={p.value} className="h-11 flex-1 px-4 whitespace-nowrap data-[state=on]:bg-accent data-[state=on]:text-accent-foreground">
              {p.label}
            </ToggleGroupItem>
          ))}
        </ToggleGroup>
      </div>
      {found.isPending && <LoadingRows />}
      {found.isError && <ErrorState message={found.error.message} onRetry={() => void found.refetch()} />}
      {data && data.count === 0 && (
        <EmptyState title={data.text ? `Nenhum gasto com “${data.text}” neste período.` : 'Nenhum gasto neste período.'}>
          Procure pelo nome que aparece em Finanças, ou por uma categoria.
        </EmptyState>
      )}
      {data && data.count > 0 && (
        <div className={cn('flex flex-col gap-8 transition-opacity', found.isPlaceholderData && 'opacity-60')}>
          <Total data={data} />
          {data.places.length > 1 && <Places data={data} onPick={(name) => put('texto', `"${name}"`)} />}
          <div>
            <h2 id="found-list" className={HEADING}>
              Lançamentos · {data.count}
            </h2>
            <ul aria-labelledby="found-list" className="divide-y rounded-[var(--radius)] border bg-card">
              {data.items.map((item) => (
                <TransactionRow key={item.id} item={item} today={today} onOpen={() => setEditing(item)} />
              ))}
            </ul>
            {data.count > data.items.length && <p className="mt-2 text-xs text-muted-foreground">Aqui estão os {data.items.length} mais novos. O total conta todos.</p>}
          </div>
        </div>
      )}
      <TransactionSheet target={editing} onClose={() => setEditing(null)} />
    </section>
  )
}

function Total({ data }: { data: Spending }) {
  const most = Math.max(...data.months.map((m) => m.total_cents), 1)
  const what = data.category ? `na categoria ${data.category}` : data.text ? `com “${data.text}”` : 'ao todo'
  return (
    <section aria-label="Total" className="rounded-2xl border bg-card p-5">
      <p className="text-sm break-words text-muted-foreground">Gastos {what}</p>
      <p aria-live="polite" className="text-3xl font-semibold tracking-tight tabular-nums">
        {formatCents(data.total_cents)}
      </p>
      <p className="mt-1 flex flex-wrap gap-x-3 text-sm text-muted-foreground tabular-nums">
        <span>{data.count === 1 ? '1 lançamento' : `${data.count} lançamentos`}</span>
        {data.average_cents !== null && <span>{formatCents(data.average_cents)} por mês, em média</span>}
        {data.refunds_cents > 0 && <span>{formatCents(data.refunds_cents)} voltaram em estornos</span>}
      </p>
      <ol className="mt-5 flex gap-1 sm:gap-2">
        {data.months.map((m) => (
          <li key={m.month} className="min-w-0 flex-1">
            <Link
              to={`/financas?mes=${m.month}`}
              title={`${formatMonth(m.month)}: ${formatCents(m.total_cents)}`}
              aria-label={`${formatMonth(m.month)}: ${formatCents(m.total_cents)}`}
              className="group flex flex-col items-center gap-1.5 rounded-md text-xs text-muted-foreground outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              <span aria-hidden className="flex h-24 w-full items-end justify-center">
                <span
                  className={cn('w-full max-w-8 rounded-t', m.total_cents ? 'min-h-1 bg-primary group-hover:bg-primary/80' : 'h-px bg-border')}
                  style={m.total_cents ? { height: `${(m.total_cents / most) * 100}%` } : undefined}
                />
              </span>
              <span aria-hidden>{formatMonth(m.month).slice(0, 3)}</span>
            </Link>
          </li>
        ))}
      </ol>
    </section>
  )
}

/** Tocar num lugar procura só por ele: as aspas deixam de fora os de nome parecido. */
function Places({ data, onPick }: { data: Spending; onPick: (name: string) => void }) {
  return (
    <section aria-label="Onde mais">
      <h2 className={HEADING}>Onde mais</h2>
      <ol className="divide-y rounded-[var(--radius)] border bg-card">
        {data.places.map((place) => (
          <li key={place.name}>
            <button
              type="button"
              onClick={() => onPick(place.name)}
              className="flex min-h-12 w-full items-center justify-between gap-3 rounded-md px-4 py-2 text-left text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              <span className="min-w-0">
                <span className="block truncate">{place.name}</span>
                <span className="block text-xs text-muted-foreground">{place.count === 1 ? 'uma vez' : `${place.count} vezes`}</span>
              </span>
              <span className="shrink-0 font-medium tabular-nums">{formatCents(place.total_cents)}</span>
            </button>
          </li>
        ))}
      </ol>
    </section>
  )
}
