import { ChevronLeft, ChevronRight, Plus } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import type { Bill, MonthSummary, Overview, Transaction } from '@/api/client'
import { EmptyState, ErrorState, LoadingRows } from '@/components/StatusViews'
import { Button } from '@/components/ui/button'
import { clearWaiting, waitingFile } from '@/features/cards/incoming'
import { useAccounts } from '@/features/accounts/useAccounts'
import { useCards } from '@/features/cards/useCards'
import { useInvestments } from '@/features/investments/useInvestments'
import { addMonths, formatDue, formatMonth, todayISO } from '@/lib/dates'
import { formatCents } from '@/lib/money'
import { listed } from '@/lib/text'
import { askedId, useLinkRequest } from '@/lib/useLinkRequest'
import { cn } from '@/lib/utils'
import { Bills } from './Bills'
import { BillSheet } from './BillSheet'
import { BudgetSheet } from './BudgetSheet'
import { CategoryBars } from './CategoryBars'
import { FreedomCard } from './FreedomCard'
import { MonthsChart } from './MonthsChart'
import { OutlookCard } from './OutlookCard'
import { TransactionSheet, type SheetTarget } from './TransactionSheet'
import { useMonthSummary, useTransactions } from './useFinance'
import { useOverview } from './usePlanning'

const HEADING = 'text-xs font-semibold tracking-wider text-muted-foreground uppercase'

export function FinancePage() {
  const today = todayISO()
  const [month, setMonth] = useState(today.slice(0, 7))
  const [photo, setPhoto] = useState(waitingFile) // um comprovante enviado pela Conversa
  const [target, setTarget] = useState<SheetTarget>(photo && 'new')
  useEffect(clearWaiting, [])
  const summary = useMonthSummary(month)
  const items = useTransactions(month)
  const overview = useOverview(month)
  // Uma conta cadastrada depois do vencimento só vale no mês seguinte: sem dizer, parece que sumiu.
  const following = useOverview(addMonths(month, 1))
  const present = new Set(overview.data?.bills.map((b) => b.id))
  const starting = overview.data ? (following.data?.bills ?? []).filter((b) => !present.has(b.id)) : []
  const [bill, setBill] = useState<Bill | 'new' | null>(null)
  const [category, setCategory] = useState<string | null>(null)
  const [asked, setAsked] = useState<number | null>(null)
  useLinkRequest((params) => {
    const link = params.get('mes') ?? ''
    if (/^\d{4}-\d{2}$/.test(link)) setMonth(link)
    if (params.has('novo')) setTarget('new')
    setAsked(askedId(params))
  })
  const error = summary.error ?? items.error ?? overview.error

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
            void overview.refetch()
          }}
        />
      )}
      {!error && (summary.isPending || items.isPending || overview.isPending) && <LoadingRows />}

      {summary.data && items.data && overview.data && (
        <>
          <Totals summary={summary.data} overview={overview.data} current={month === today.slice(0, 7)} />
          {month === today.slice(0, 7) && <OutlookCard />}
          <MoreMoney month={month} />
          <div>
            <div className="mb-2 flex items-center justify-between gap-3">
              <h2 className={HEADING}>Contas fixas</h2>
              <button type="button" onClick={() => setBill('new')} className="-my-2 rounded-md py-2 text-sm font-medium text-primary underline-offset-4 hover:underline">
                Nova conta fixa
              </button>
            </div>
            {overview.data.bills.length > 0 ? (
              <Bills bills={overview.data.bills} today={today} label="Contas do mês" onOpen={setBill} />
            ) : (
              !starting.length && <p className="text-sm text-muted-foreground">Cadastre o que se repete todo mês e pague com um toque.</p>
            )}
            {starting.length > 0 && (
              <p className="mt-2 text-sm text-muted-foreground">
                A partir de {formatMonth(addMonths(month, 1))}: {listed(starting.map((b) => b.name))}.{' '}
                <button type="button" onClick={() => setMonth(addMonths(month, 1))} className="-my-2 py-2 font-medium text-primary underline-offset-4 hover:underline">
                  Ver
                </button>
              </p>
            )}
          </div>
          {items.data.length === 0 ? (
            <EmptyState title="Nada lançado neste mês.">
              Toque em Lançar, ou diga ao Jarvis: “gastei 32,50 no almoço”.
            </EmptyState>
          ) : (
            <>
              {(summary.data.categories.length > 0 || overview.data.budgets.length > 0) && (
                <div className="flex flex-col gap-3">
                  <h2 className={HEADING}>Gastos por categoria</h2>
                  <CategoryBars categories={summary.data.categories} budgets={overview.data.budgets} onOpen={setCategory} />
                  <p className="text-xs text-muted-foreground">Toque numa categoria para definir um limite por mês.</p>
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
          {overview.data.months.some((m) => m.income_cents + m.expense_cents > 0) && (
            <div>
              <h2 className={cn(HEADING, 'mb-2')}>Seis meses</h2>
              <MonthsChart months={overview.data.months} />
            </div>
          )}
          <FreedomCard freedom={overview.data.freedom} />
        </>
      )}

      <BillSheet target={bill} onClose={() => setBill(null)} />
      <BudgetSheet
        category={category}
        budget={overview.data?.budgets.find((b) => b.category === category)}
        onClose={() => setCategory(null)}
      />
      <TransactionSheet
        photo={photo}
        target={target ?? items.data?.find((item) => item.id === asked) ?? null}
        onClose={() => {
          setTarget(null)
          setAsked(null)
          setPhoto(null)
        }}
      />
    </section>
  )
}

/** Os caminhos para o mês, Faturas e Investimentos, com o número que mais interessa. */
function MoreMoney({ month }: { month: string }) {
  const next = useCards().data?.upcoming[0]
  const last = useAccounts().data?.[0]
  const portfolio = useInvestments().data
  const links = [
    {
      to: `/mes?mes=${month}`,
      title: 'Fechamento do mês',
      hint: 'O que mudou, onde mais foi e o que você construiu',
    },
    {
      to: '/faturas',
      title: 'Faturas do cartão',
      hint: next ? `${formatCents(next.total_cents)} em parcelas para ${formatMonth(next.month)}` : 'Traga o arquivo do banco e veja para onde foi',
    },
    {
      to: '/extrato',
      title: 'Extrato da conta',
      hint: last ? `${last.account}, até ${last.last_day.slice(8)}/${last.last_day.slice(5, 7)}` : 'Salário, Pix e boletos de uma vez só',
    },
    {
      to: '/investimentos',
      title: 'Investimentos',
      hint: portfolio?.investments.length ? `${formatCents(portfolio.total_cents)} hoje` : 'Quanto você tem e quanto está rendendo',
    },
  ]
  return (
    <nav aria-label="Mais das finanças" className="divide-y rounded-[var(--radius)] border bg-card">
      {links.map(({ to, title, hint }) => (
        <Link key={to} to={to} className="flex min-h-14 items-center justify-between gap-3 px-4 py-2.5 hover:bg-muted/50">
          <span className="min-w-0">
            <span className="block text-sm font-medium">{title}</span>
            <span className="block text-xs text-muted-foreground tabular-nums">{hint}</span>
          </span>
          <ChevronRight className="size-4 shrink-0 text-muted-foreground" aria-hidden />
        </Link>
      ))}
    </nav>
  )
}

type TotalsProps = { summary: MonthSummary; overview: Overview; current: boolean }

function Totals({ summary, overview, current }: TotalsProps) {
  const small = [
    { label: 'Receitas', cents: summary.income_cents },
    { label: 'Gastos', cents: summary.expense_cents },
  ]
  return (
    <dl className="grid grid-cols-2 gap-x-4 gap-y-3 rounded-[var(--radius)] border bg-card p-4">
      <div className="col-span-2">
        <dt className="text-xs text-muted-foreground">Saldo do mês</dt>
        <dd className="text-xl font-semibold tracking-tight tabular-nums">
          {formatCents(summary.balance_cents)}
        </dd>
      </div>
      {small.map(({ label, cents }) => (
        <div key={label}>
          <dt className="text-xs text-muted-foreground">{label}</dt>
          <dd className="text-base font-medium tabular-nums">{formatCents(cents)}</dd>
        </div>
      ))}
      <div className="col-span-2 flex flex-col gap-1 border-t pt-3 text-xs text-muted-foreground tabular-nums">
        {overview.before_cents > 0 && (
          <p>
            Mês anterior{current && ', até este dia'}: {formatCents(overview.before_cents)} em gastos
          </p>
        )}
        <p>Previsto, ainda a pagar: {formatCents(overview.open_expense_cents)}</p>
        {overview.open_income_cents > 0 && <p>Previsto, ainda a receber: {formatCents(overview.open_income_cents)}</p>}
      </div>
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
