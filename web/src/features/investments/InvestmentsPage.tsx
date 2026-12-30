import { ChevronLeft, Plus } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import type { Investment, Portfolio } from '@/api/client'
import { FormSheet } from '@/components/FormSheet'
import { EmptyState, ErrorState, LoadingRows } from '@/components/StatusViews'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { usePlanning } from '@/features/finance/usePlanning'
import { formatDue, todayISO } from '@/lib/dates'
import { centsToInput, formatCents } from '@/lib/money'
import { InvestmentForm } from './InvestmentForm'
import { InvestmentSheet } from './InvestmentSheet'
import { rateToInput, termsOf } from './terms'
import { useInvest, useInvestments } from './useInvestments'
import { Yields } from './Yields'

const HEADING = 'mb-2 section-title'

export function InvestmentsPage() {
  const portfolio = useInvestments()
  const [adding, setAdding] = useState(false)
  const [opened, setOpened] = useState<number | null>(null)
  const data = portfolio.data

  return (
    <section className="flex flex-col gap-6">
      <header className="flex items-center gap-1">
        <Button asChild variant="ghost" size="icon" className="-ml-3 size-11">
          <Link to="/financas" aria-label="Voltar para Dinheiro">
            <ChevronLeft className="size-5" aria-hidden />
          </Link>
        </Button>
        <h1 className="flex-1 text-xl font-semibold tracking-tight">Investimentos</h1>
        <Button className="h-11 gap-1.5 px-4" onClick={() => setAdding(true)}>
          <Plus className="size-5 max-sm:hidden" aria-hidden />
          Adicionar
        </Button>
      </header>

      {portfolio.isPending && <LoadingRows />}
      {portfolio.isError && <ErrorState message={portfolio.error.message} onRetry={() => void portfolio.refetch()} />}
      {data && data.investments.length === 0 && (
        <EmptyState title="Nenhum investimento por aqui ainda.">
          Diga quanto tem e quantos % do CDI rende. O Jarvis estima todo dia, e você corrige com o valor real quando quiser.
        </EmptyState>
      )}
      {data && data.investments.length > 0 && (
        <>
          <Summary data={data} />
          <Link to="/evolucao" className="-my-3 inline-flex min-h-11 items-center self-start rounded-md text-sm font-medium text-primary underline-offset-4 hover:underline">
            Ver no tempo
          </Link>
          {data.cdi === null && <CdiForm />}
          <ul aria-label="Investimentos" className="flex flex-col gap-3">
            {data.investments.map((item) => (
              <li key={item.id}>
                <Card item={item} onOpen={() => setOpened(item.id)} />
              </li>
            ))}
          </ul>
          <Yields />
          <Projections data={data} />
          <UseAsReserve cents={data.total_cents - data.pension_cents} />
        </>
      )}

      <FormSheet open={adding} onClose={() => setAdding(false)} title="Novo investimento" description="O que você já tem ou acabou de abrir.">
        <InvestmentForm onDone={() => setAdding(false)} />
      </FormSheet>
      <InvestmentSheet item={data?.investments.find((i) => i.id === opened) ?? null} onClose={() => setOpened(null)} />
    </section>
  )
}

function Summary({ data }: { data: Portfolio }) {
  const rows = [
    { label: 'Rendimento até hoje', cents: data.earned_cents },
    { label: 'Você pôs', cents: data.own_cents },
    { label: 'A empresa pôs', cents: data.company_cents },
    { label: 'Você retirou', cents: data.withdrawn_cents },
  ].filter((row, i) => i < 2 || row.cents > 0)
  return (
    <div className="panel p-4">
      <p className="text-xs text-muted-foreground">Total hoje{data.investments.some((i) => i.estimated) && ', com estimativa'}</p>
      <p className="text-2xl font-semibold tracking-tight tabular-nums">{formatCents(data.total_cents)}</p>
      <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-3 border-t pt-3">
        {rows.map(({ label, cents }) => (
          <div key={label}>
            <dt className="text-xs text-muted-foreground">{label}</dt>
            <dd className="text-base font-medium tabular-nums">{formatCents(cents)}</dd>
          </div>
        ))}
      </dl>
      {data.cdi !== null && data.cdi_date && (
        <p className="mt-3 border-t pt-3 text-xs text-muted-foreground tabular-nums">
          CDI de {formatDue(data.cdi_date, todayISO())}: {rateToInput(data.cdi)}% ao ano
        </p>
      )}
    </div>
  )
}

function CdiForm() {
  const [rate, setRate] = useState('')
  const save = useInvest('/api/investimentos/definir_cdi')
  return (
    <form
      onSubmit={(event: FormEvent) => {
        event.preventDefault()
        save.mutate({ rate })
      }}
      className="flex flex-col gap-3 rounded-[var(--radius)] border border-dashed p-4"
    >
      <p className="text-sm text-muted-foreground">O Jarvis busca o CDI no Banco Central em até um minuto. Sem internet, informe aqui.</p>
      <div className="flex items-end gap-3">
        <div className="flex min-w-0 flex-1 flex-col gap-2">
          <Label htmlFor="cdi-rate">CDI por ano (%)</Label>
          <Input id="cdi-rate" inputMode="decimal" value={rate} onChange={(e) => setRate(e.target.value)} className="h-11 tabular-nums" />
        </div>
        <Button type="submit" variant="outline" className="h-11" disabled={save.isPending || !rate.trim()}>
          Usar
        </Button>
      </div>
    </form>
  )
}

function Card({ item, onOpen }: { item: Investment; onOpen: () => void }) {
  const monthly = item.plan ? item.plan.own_cents + item.plan.company_cents : 0
  const details = [
    item.confirmed_date && `Saldo real de ${formatDue(item.confirmed_date, todayISO())}: ${formatCents(item.confirmed_cents ?? 0)}`,
    item.real_rate !== null && `Na prática, rendeu ${rateToInput(item.real_rate)}% do CDI`,
    item.net_cents !== null && item.net_cents !== item.value_cents && `Tirando o imposto, cerca de ${formatCents(item.net_cents)}`,
    monthly > 0 && `Entram ${formatCents(monthly)} todo dia ${item.plan?.day}${item.plan?.company_cents ? `, ${formatCents(item.plan.company_cents)} da empresa` : ''}`,
    !item.has_estimate && item.kind !== 'cdi' && 'Sem taxa: o valor muda quando você informar o saldo',
    item.note,
  ].filter(Boolean)
  return (
    <button
      type="button"
      onClick={onOpen}
      className="flex w-full flex-col gap-2 panel p-4 text-left outline-none hover:bg-muted/50 focus-visible:ring-2 focus-visible:ring-ring"
    >
      <span className="flex w-full items-start justify-between gap-3">
        <span className="min-w-0">
          <span className="block text-sm font-medium break-words">{item.name}</span>
          <span className="block text-xs text-muted-foreground">{termsOf(item)}</span>
        </span>
        <span className="shrink-0 text-right">
          <span className="block text-base font-semibold tabular-nums">{formatCents(item.value_cents)}</span>
          <span className="block text-xs text-muted-foreground tabular-nums">
            {item.estimated && 'estimado · '}
            {item.earned_cents >= 0 && '+'}
            {formatCents(item.earned_cents)}
          </span>
        </span>
      </span>
      {details.length > 0 && (
        <span className="flex flex-col gap-0.5 text-xs text-muted-foreground tabular-nums">
          {details.map((text) => (
            <span key={String(text)}>{text}</span>
          ))}
        </span>
      )}
    </button>
  )
}

function Projections({ data }: { data: Portfolio }) {
  const most = Math.max(...data.projections.map((p) => p.total_cents), 1)
  const monthly = data.monthly_own_cents + data.monthly_company_cents
  return (
    <div>
      <h2 className={HEADING}>Projeção</h2>
      <div className="flex flex-col gap-3 panel p-4">
        <ul aria-label="Projeção" className="flex flex-col gap-3">
          {data.projections.map((p) => (
            <li key={p.years} className="flex flex-col gap-1">
              <span className="flex justify-between gap-3 text-sm">
                <span>{p.years === 1 ? 'Em 1 ano' : `Em ${p.years} anos`}</span>
                <span className="font-medium tabular-nums">{formatCents(p.total_cents)}</span>
              </span>
              <span aria-hidden className="flex h-1.5 overflow-hidden rounded-full bg-muted">
                <span className="h-full bg-primary" style={{ width: `${(p.put_cents / most) * 100}%` }} />
                <span className="h-full bg-primary/40" style={{ width: `${((p.total_cents - p.put_cents) / most) * 100}%` }} />
              </span>
              <span className="text-xs text-muted-foreground tabular-nums">{formatCents(p.total_cents - p.put_cents)} de rendimento</span>
            </li>
          ))}
        </ul>
        <p className="text-xs text-muted-foreground tabular-nums">
          Se a taxa de hoje {monthly > 0 ? `e os aportes de ${formatCents(monthly)} por mês continuarem iguais` : 'continuar igual'}. Sem descontar imposto nem inflação.
        </p>
      </div>
    </div>
  )
}

/** A previdência fica de fora: em geral não dá para sacar numa emergência. */
function UseAsReserve({ cents }: { cents: number }) {
  const save = usePlanning('/api/planejamento/atualizar_liberdade')
  if (cents <= 0) return null
  return (
    <div className="flex flex-col gap-2">
      <Button variant="outline" className="h-11" disabled={save.isPending} onClick={() => save.mutate({ reserve: centsToInput(cents) })}>
        Usar {formatCents(cents)} na meta de liberdade
      </Button>
      <p className="text-xs text-muted-foreground">É o total sem a previdência, que em geral não dá para sacar numa emergência.</p>
    </div>
  )
}
