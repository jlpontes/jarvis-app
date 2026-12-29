import { ChevronLeft, ChevronRight, Plus } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import type { MonthSummary, Overview } from '@/api/client'
import { EmptyState, ErrorState, LoadingRows } from '@/components/StatusViews'
import { Button } from '@/components/ui/button'
import { clearWaiting, waitingFile } from '@/features/cards/incoming'
import { useAccounts } from '@/features/accounts/useAccounts'
import { useCards } from '@/features/cards/useCards'
import { useInvestments } from '@/features/investments/useInvestments'
import { addMonths, formatMonth, todayISO } from '@/lib/dates'
import { formatCents } from '@/lib/money'
import { listed } from '@/lib/text'
import { askedId, useLinkRequest } from '@/lib/useLinkRequest'
import { cn } from '@/lib/utils'
import { Bills } from './Bills'
import { BillSheet, type BillTarget } from './BillSheet'
import { BudgetSheet } from './BudgetSheet'
import { CategoryBars } from './CategoryBars'
import { FreedomCard } from './FreedomCard'
import { MonthsChart } from './MonthsChart'
import { OutlookCard } from './OutlookCard'
import { TransactionRow } from './TransactionRow'
import { TransactionSheet, type SheetTarget } from './TransactionSheet'
import { useMonthSummary, useTransactions } from './useFinance'
import { useOverview } from './usePlanning'

const HEADING = 'section-title'

/** Quantos lançamentos aparecem antes de “Ver os N lançamentos”. */
const FEW = 8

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
  const [bill, setBill] = useState<BillTarget>(null)
  const [category, setCategory] = useState<string | null>(null)
  const [asked, setAsked] = useState<number | null>(null)
  const [all, setAll] = useState(false)
  useLinkRequest((params) => {
    const link = params.get('mes') ?? ''
    if (/^\d{4}-\d{2}$/.test(link)) setMonth(link)
    if (params.has('novo')) setTarget('new')
    setAsked(askedId(params))
  })
  // Sobrar um ou dois não vale um botão.
  const shown = all || (items.data?.length ?? 0) <= FEW + 2 ? (items.data ?? []) : (items.data ?? []).slice(0, FEW)
  const error = summary.error ?? items.error ?? overview.error

  return (
    <section className="flex flex-col gap-6">
      <header className="flex items-center justify-between gap-4">
        <h1 className="text-xl font-semibold tracking-tight">Dinheiro</h1>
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
        // Celular: uma coluna, nesta ordem. Tela larga: o mês e os caminhos à esquerda, o detalhe à direita.
        <div className="grid items-start gap-6 @4xl:grid-cols-2 @4xl:gap-10">
          <div className="flex min-w-0 flex-col gap-6">
            <Totals summary={summary.data} overview={overview.data} current={month === today.slice(0, 7)} />
            {month === today.slice(0, 7) && <OutlookCard />}
            <MoreMoney month={month} />
          </div>
          <div className="flex min-w-0 flex-col gap-6">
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
                    <p className="text-xs text-muted-foreground">Toque numa categoria para ver os gastos ou definir um limite.</p>
                  </div>
                )}
                <div>
                  <h2 id="tx-list" className="mb-2 section-title">
                    Lançamentos · {items.data.length}
                  </h2>
                  <ul aria-labelledby="tx-list" className="divide-y panel">
                    {shown.map((item) => (
                      <TransactionRow key={item.id} item={item} today={today} onOpen={() => setTarget(item)} />
                    ))}
                  </ul>
                  {shown.length < items.data.length && (
                    <Button variant="ghost" className="mt-1 h-11 w-full text-primary" onClick={() => setAll(true)}>
                      Ver os {items.data.length} lançamentos
                    </Button>
                  )}
                </div>
              </>
            )}
            {overview.data.months.some((m) => m.income_cents + m.expense_cents > 0) && (
              <div>
                <h2 className={cn(HEADING, 'mb-2')}>Seis meses</h2>
                <MonthsChart key={month} months={overview.data.months} open={month} onOpen={setMonth} />
              </div>
            )}
            <FreedomCard freedom={overview.data.freedom} />
          </div>
        </div>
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
        onSalary={() => {
          setTarget(null)
          setBill('salary')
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
      to: '/gastos',
      title: 'Procurar gastos',
      hint: 'Quanto foi com um lugar ou categoria, mês a mês',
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
      to: '/salario',
      title: 'Salário',
      hint: 'Do bruto ao líquido, com horas extras e descontos',
    },
    {
      to: '/investimentos',
      title: 'Investimentos',
      hint: portfolio?.investments.length ? `${formatCents(portfolio.total_cents)} hoje` : 'Quanto você tem e quanto está rendendo',
    },
  ]
  return (
    <nav aria-label="Mais das finanças" className="divide-y panel">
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
    <dl className="grid grid-cols-2 gap-x-4 gap-y-3 panel p-4">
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
