import type { YieldItem, YieldReport } from '@/api/client'
import { formatMonth } from '@/lib/dates'
import { formatCents } from '@/lib/money'
import { rateToInput } from './terms'
import { useYields } from './useInvestments'

/** A análise dos juros: quanto rende por mês, e se ganha do CDI e da inflação. */
export function Yields() {
  const data = useYields().data
  if (!data || (data.items.every((item) => item.yearly === null) && data.months.every((m) => m.earned_cents === 0))) return null
  return (
    <section aria-label="Juros">
      <h2 className="mb-2 text-xs font-semibold tracking-wider text-muted-foreground uppercase">Juros</h2>
      <div className="flex flex-col gap-4 rounded-[var(--radius)] border bg-card p-4">
        {data.month_cents > 0 && (
          <div>
            <p className="text-xs text-muted-foreground">Rendendo por mês, na taxa de hoje</p>
            <p className="text-xl font-semibold tracking-tight tabular-nums">{formatCents(data.month_cents)}</p>
          </div>
        )}
        <Months months={data.months} />
        <ul aria-label="Juros de cada investimento" className="divide-y border-t">
          {data.items.map((item) => (
            <li key={item.id} className="py-3 text-sm">
              <span className="flex justify-between gap-3">
                <span className="min-w-0 font-medium break-words">{item.name}</span>
                {item.month_cents !== null && <span className="shrink-0 tabular-nums">{formatCents(item.month_cents)} por mês</span>}
              </span>
              <span className="mt-0.5 flex flex-col gap-0.5 text-xs text-muted-foreground tabular-nums">
                {details(item).map((text) => (
                  <span key={text}>{text}</span>
                ))}
              </span>
            </li>
          ))}
        </ul>
        <p className="border-t pt-3 text-xs text-muted-foreground tabular-nums">
          Estimativa. {data.inflation !== null && data.inflation_month && `Inflação (IPCA) de ${rateToInput(data.inflation)}% em 12 meses, até ${formatMonth(data.inflation_month)}. `}
          O imposto é o de quem deixa o dinheiro por mais de 2 anos: 15% do rendimento. Antes disso, é maior.
          {data.items.some((item) => item.kind === 'pension') && ' O da previdência depende do seu plano e não entra na conta.'}
        </p>
      </div>
    </section>
  )
}

function details(item: YieldItem): string[] {
  if (item.yearly === null) {
    return [item.kind === 'other' ? 'Sem taxa combinada: o rendimento aparece quando você informa o saldo real.' : 'Informe a taxa, ou o saldo real de vez em quando, para o Jarvis analisar.']
  }
  const net = item.taxed && item.yearly_net !== null ? `, ${rateToInput(item.yearly_net)}% já sem o imposto` : ''
  const found = [`${rateToInput(item.yearly)}% ao ano${net}`]
  const real = item.above_inflation
  if (real !== null) found.push(`${rateToInput(Math.abs(real))}% ao ano ${real >= 0 ? 'acima' : 'abaixo'} da inflação`)
  const gap = item.year_gap_cents
  if (gap) found.push(`${formatCents(Math.abs(gap))} ${gap > 0 ? 'a mais' : 'a menos'} por ano que ${item.kind === 'pension' ? '' : 'um CDB de '}100% do CDI`)
  return found
}

function Months({ months }: { months: YieldReport['months'] }) {
  const most = Math.max(...months.map((m) => Math.abs(m.earned_cents)), 1)
  if (months.every((m) => m.earned_cents === 0)) return null
  return (
    <ul aria-label="Rendimento de cada mês" className="flex flex-col gap-2">
      {months.map((m, i) => (
        <li key={m.month} className="flex flex-col gap-1 text-sm">
          <span className="flex justify-between gap-3">
            <span className="first-letter:uppercase">
              {formatMonth(m.month)}
              {i === months.length - 1 && <span className="text-muted-foreground">, até hoje</span>}
            </span>
            <span className="tabular-nums">{formatCents(m.earned_cents)}</span>
          </span>
          <span aria-hidden className="h-1.5 overflow-hidden rounded-full bg-muted">
            <span className="block h-full rounded-full bg-primary" style={{ width: `${(Math.max(m.earned_cents, 0) / most) * 100}%` }} />
          </span>
        </li>
      ))}
    </ul>
  )
}
