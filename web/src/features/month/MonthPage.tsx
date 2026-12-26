import { ChevronLeft, ChevronRight } from 'lucide-react'
import type { ReactNode } from 'react'
import { Link, useSearchParams } from 'react-router'
import type { MonthReport } from '@/api/client'
import { EmptyState, ErrorState, LoadingRows } from '@/components/StatusViews'
import { Button } from '@/components/ui/button'
import { usePlanning } from '@/features/finance/usePlanning'
import { formatMinutes } from '@/features/routine/day'
import { addMonths, formatMonth, todayISO } from '@/lib/dates'
import { formatCents } from '@/lib/money'
import { cn } from '@/lib/utils'
import { useMonth } from './useMonth'

const MONTH = /^\d{4}-\d{2}$/
/** Nos primeiros dias, "o mês" ainda é o que acabou de fechar. Igual ao servidor. */
const JUST_CLOSED = 7
/** Menos de 10% para cima ou para baixo é um mês igual aos outros. */
const NOTABLE = 0.1

/** Um mês inteiro numa página: o dinheiro, o que mudou e o que foi construído. */
export function MonthPage() {
  const [params, setParams] = useSearchParams()
  const today = todayISO()
  const current = today.slice(0, 7)
  const usual = Number(today.slice(8)) <= JUST_CLOSED ? addMonths(current, -1) : current
  const asked = params.get('mes') ?? ''
  const month = MONTH.test(asked) && asked <= current ? asked : usual
  const report = useMonth(month)
  const go = (count: number) => setParams({ mes: addMonths(month, count) }, { replace: true })
  const data = report.data

  return (
    <section className="flex flex-col gap-8">
      <header className="flex items-center gap-1">
        <Button asChild variant="ghost" size="icon" className="-ml-3 size-11">
          <Link to="/financas" aria-label="Voltar para Finanças">
            <ChevronLeft className="size-5" aria-hidden />
          </Link>
        </Button>
        <div className="min-w-0 flex-1">
          <h1 className="text-xl font-semibold tracking-tight">O mês</h1>
          <p aria-live="polite" className="text-sm text-muted-foreground first-letter:uppercase">
            {formatMonth(month)}
            {month === current && ', até agora'}
          </p>
        </div>
        <Button variant="ghost" size="icon" className="size-11" aria-label="Mês anterior" onClick={() => go(-1)}>
          <ChevronLeft aria-hidden />
        </Button>
        <Button variant="ghost" size="icon" className="size-11" aria-label="Próximo mês" disabled={month >= current} onClick={() => go(1)}>
          <ChevronRight aria-hidden />
        </Button>
      </header>
      {report.isPending && <LoadingRows />}
      {report.isError && <ErrorState message={report.error.message} onRetry={() => void report.refetch()} />}
      {data?.empty && <EmptyState title="Nada anotado neste mês.">Lançamentos, hábitos e tarefas aparecem aqui sozinhos.</EmptyState>}
      {data && !data.empty && (
        <div className={cn('grid gap-8 transition-opacity xl:grid-cols-2 xl:gap-10', report.isPlaceholderData && 'opacity-60')}>
          <div className="flex min-w-0 flex-col gap-8">
            <Money data={data} />
            <Ideas data={data} />
            <Places data={data} />
          </div>
          <div className="flex min-w-0 flex-col gap-8">
            <Life data={data} />
            <Categories data={data} />
          </div>
        </div>
      )}
    </section>
  )
}

function Block({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section aria-label={title}>
      <h2 className="mb-3 text-xs font-semibold tracking-wider text-muted-foreground uppercase">{title}</h2>
      {children}
    </section>
  )
}

function limitsKept(kept: number, all: number): string {
  if (kept === all) return all === 1 ? 'O seu limite foi respeitado.' : `Os ${all} limites foram respeitados.`
  return kept ? `${kept} de ${all} limites respeitados.` : 'Os gastos passaram do limite. Talvez ele esteja baixo demais.'
}

function Money({ data }: { data: MonthReport }) {
  if (!data.income_cents && !data.expense_cents && !data.invested_cents && !data.earned_cents) return null
  const left = data.income_cents - data.expense_cents
  const gap = data.usual_expense_cents === null ? null : data.expense_cents - data.usual_expense_cents
  const lines = [
    gap !== null &&
      (Math.abs(gap) < 100
        ? `Gastos iguais ao seu normal.`
        : `Gastos ${formatCents(Math.abs(gap))} ${gap > 0 ? 'acima' : 'abaixo'} do seu normal, que é ${formatCents(data.usual_expense_cents ?? 0)}.`),
    data.limits > 0 && !data.partial && limitsKept(data.kept_limits, data.limits),
    data.fees_cents > 0 && `${formatCents(data.fees_cents)} foram juros e multas.`,
    data.invested_cents > 0 && `${formatCents(data.invested_cents)} investidos por você${data.company_cents > 0 ? `, e ${formatCents(data.company_cents)} pela empresa` : ''}.`,
    data.earned_cents > 0 && `Investimentos renderam perto de ${formatCents(data.earned_cents)}.`,
  ].filter((line) => line !== false)
  return (
    <Block title="Dinheiro">
      <div className="rounded-2xl border bg-card p-5">
        {data.income_cents > 0 ? (
          <>
            <p className="text-sm text-muted-foreground">{left >= 0 ? 'Sobrou' : 'Saiu a mais do que entrou'}</p>
            <p className="flex flex-wrap items-baseline gap-x-3">
              <span className="text-3xl font-semibold tracking-tight tabular-nums">{formatCents(Math.abs(left))}</span>
              {left > 0 && <span className="text-sm text-muted-foreground tabular-nums">{data.saved_percent}% do que entrou</span>}
            </p>
            <p className="mt-1 flex flex-wrap gap-x-3 text-sm text-muted-foreground tabular-nums">
              <span>Entrou {formatCents(data.income_cents)}</span>
              <span>Saiu {formatCents(data.expense_cents)}</span>
            </p>
          </>
        ) : (
          <>
            <p className="text-sm text-muted-foreground">Gastos</p>
            <p className="text-3xl font-semibold tracking-tight tabular-nums">{formatCents(data.expense_cents)}</p>
            <p className="mt-1 text-sm text-muted-foreground">Sem receitas lançadas, não dá para dizer quanto sobrou.</p>
          </>
        )}
        {lines.length > 0 && (
          <ul className="mt-4 flex flex-col gap-1.5 border-t pt-4 text-sm tabular-nums">
            {lines.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        )}
      </div>
    </Block>
  )
}

/** Um limite para o que passou do normal. A pessoa aceita, ou só segue a vida. */
function Ideas({ data }: { data: MonthReport }) {
  const save = usePlanning('/api/planejamento/definir_orcamento')
  if (data.ideas.length === 0) return null
  return (
    <Block title="Para o próximo mês">
      <ul className="flex flex-col gap-3">
        {data.ideas.map((idea) => (
          <li key={idea.category} className="flex flex-wrap items-center gap-3 rounded-2xl border border-primary/30 bg-accent p-4 text-accent-foreground">
            <span className="min-w-52 flex-1 text-sm">
              <span className="block font-medium first-letter:uppercase">
                {idea.category} foi a {formatCents(idea.total_cents)}
              </span>
              <span className="opacity-80">O seu normal é {formatCents(idea.usual_cents)}.</span>
            </span>
            <Button
              className="h-11 px-4"
              disabled={save.isPending}
              onClick={() => save.mutate({ category: idea.category, limit: String(idea.limit_cents / 100) })}
            >
              Limite de {formatCents(idea.limit_cents)}
            </Button>
          </li>
        ))}
      </ul>
    </Block>
  )
}

function Places({ data }: { data: MonthReport }) {
  if (data.places.length === 0) return null
  return (
    <Block title="Onde mais foi, fora as contas fixas">
      <ol className="divide-y rounded-[var(--radius)] border bg-card">
        {data.places.map((place) => (
          <li key={place.name} className="flex min-h-12 items-center justify-between gap-3 px-4 py-2 text-sm">
            <span className="min-w-0">
              <span className="block truncate">{place.name}</span>
              <span className="block text-xs text-muted-foreground">{place.count === 1 ? 'uma vez' : `${place.count} vezes`}</span>
            </span>
            <span className="shrink-0 font-medium tabular-nums">{formatCents(place.total_cents)}</span>
          </li>
        ))}
      </ol>
    </Block>
  )
}

/** A barra é o mês; o risco, o normal. */
function Categories({ data }: { data: MonthReport }) {
  const shown = data.categories.slice(0, 8)
  if (shown.length === 0) return null
  const max = Math.max(...shown.map((c) => Math.max(c.total_cents, c.usual_cents ?? 0)), 1)
  const compared = shown.some((c) => c.usual_cents)
  return (
    <Block title="Por categoria">
      <ul className="flex flex-col gap-3.5">
        {shown.map(({ category, total_cents, usual_cents }) => (
          <li key={category} className="flex flex-col gap-1.5">
            <span className="flex justify-between gap-3 text-sm">
              <span className="min-w-0 truncate first-letter:uppercase">{category}</span>
              <span className="shrink-0 tabular-nums">{formatCents(total_cents)}</span>
            </span>
            <span aria-hidden className="relative block h-1.5 rounded-full bg-muted">
              <span className="block h-full rounded-full bg-primary" style={{ width: `${(total_cents / max) * 100}%` }} />
              {usual_cents !== null && usual_cents > 0 && (
                <span className="absolute -top-1 h-3.5 w-0.5 rounded-full bg-foreground/70" style={{ left: `calc(${(usual_cents / max) * 100}% - 1px)` }} />
              )}
            </span>
            {usual_cents !== null && usual_cents > 0 && Math.abs(total_cents - usual_cents) >= usual_cents * NOTABLE && (
              <span className="text-xs text-muted-foreground tabular-nums">
                {formatCents(Math.abs(total_cents - usual_cents))} {total_cents > usual_cents ? 'acima' : 'abaixo'} do normal
              </span>
            )}
          </li>
        ))}
      </ul>
      {compared && <p className="mt-3 text-xs text-muted-foreground">O risco marca o seu normal: a média dos {data.usual_months} meses anteriores.</p>}
    </Block>
  )
}

function Life({ data }: { data: MonthReport }) {
  const counted = [
    { label: 'no Norte', value: data.north_minutes ? formatMinutes(data.north_minutes) : null },
    { label: data.workouts === 1 ? 'treino' : 'treinos', value: data.workouts || null },
    { label: data.tasks_done === 1 ? 'tarefa concluída' : 'tarefas concluídas', value: data.tasks_done || null },
    { label: data.learnings === 1 ? 'aprendizado' : 'aprendizados', value: data.learnings || null },
    { label: data.diary_days === 1 ? 'dia no diário' : 'dias no diário', value: data.diary_days || null },
  ].filter((item) => item.value !== null)
  if (counted.length === 0 && data.habits.length === 0) return null
  return (
    <Block title="O que você construiu">
      <div className="flex flex-col gap-5 rounded-2xl border bg-card p-5">
        {counted.length > 0 && (
          <dl className="grid grid-cols-2 gap-x-4 gap-y-4 sm:grid-cols-3">
            {counted.map(({ label, value }) => (
              <div key={label} className="flex flex-col-reverse justify-end">
                <dt className="text-xs text-muted-foreground">{label}</dt>
                <dd className="text-2xl font-semibold tracking-tight tabular-nums">{value}</dd>
              </div>
            ))}
          </dl>
        )}
        {data.habits.length > 0 && (
          <ul aria-label="Hábitos do mês" className={cn('flex flex-col gap-2 text-sm', counted.length > 0 && 'border-t pt-4')}>
            {data.habits.map((habit) => (
              <li key={habit.name} className="flex justify-between gap-3">
                <span className="min-w-0 truncate">{habit.name}</span>
                <span className="shrink-0 tabular-nums">
                  {habit.days} {habit.days === 1 ? 'dia' : 'dias'}
                  {habit.before !== null && !data.partial && <span className="text-muted-foreground"> · antes, {habit.before}</span>}
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </Block>
  )
}
