import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { call, type Outlook } from '@/api/client'
import { ErrorState } from '@/components/StatusViews'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { formatMonth, todayISO } from '@/lib/dates'
import { formatCents } from '@/lib/money'

const PARTS = Array.from({ length: 24 }, (_, i) => i + 1)

type Question = { price: string; installments: number }

/** Sob "financas": um lançamento novo muda a previsão. */
function useOutlook(question: Question | null, enabled = true) {
  return useQuery({
    queryKey: ['financas', 'previsao', todayISO(), question],
    queryFn: async () => (await call('/api/previsao/sobra', question ?? { installments: 1 })).data,
    placeholderData: keepPreviousData,
    enabled,
  })
}

/** Quanto deve sobrar neste mês, e a resposta para "posso comprar isso?". Só previsão. */
export function OutlookCard() {
  const [question, setQuestion] = useState<Question | null>(null)
  const [price, setPrice] = useState('')
  const [installments, setInstallments] = useState(1)
  // Duas consultas: um preço que o Jarvis não entende não pode apagar a previsão.
  const { data, error, refetch } = useOutlook(null)
  const answer = useOutlook(question, question !== null)
  const now = data?.months[0]

  const ask = (event: FormEvent) => {
    event.preventDefault()
    setQuestion({ price, installments })
  }

  return (
    <section aria-label="Previsão do mês" className="flex flex-col gap-4 rounded-[var(--radius)] border bg-card p-4">
      {now && data.income_known && (
        <div className="tabular-nums">
          <p className="text-xs text-muted-foreground">Previsto: deve sobrar neste mês</p>
          <p className="text-xl font-semibold tracking-tight">{formatCents(now.left_cents)}</p>
          {data.daily_cents !== null && data.daily_cents > 0 && (
            <p className="text-xs text-muted-foreground">
              Dá para gastar até {formatCents(data.daily_cents)} por dia até o fim do mês
            </p>
          )}
          {data.notes.map((note) => (
            <p key={note} className="mt-1 text-xs text-muted-foreground">
              {note}
            </p>
          ))}
        </div>
      )}
      {data && !data.income_known ? (
        <p className="text-sm text-muted-foreground">
          Cadastre seu salário em “Nova conta fixa”, como receita, e o Jarvis diz quanto deve sobrar e se uma compra cabe.
        </p>
      ) : (
        <form onSubmit={ask} className="flex flex-wrap items-end gap-3">
          <div className="flex min-w-32 flex-1 flex-col gap-2">
            <Label htmlFor="buy-price">Posso comprar?</Label>
            <Input id="buy-price" inputMode="decimal" required placeholder="Preço, em R$" value={price} onChange={(e) => setPrice(e.target.value)} className="h-11 tabular-nums" />
          </div>
          <div className="flex flex-col gap-2">
            <Label htmlFor="buy-parts">Como</Label>
            <select
              id="buy-parts"
              value={installments}
              onChange={(e) => setInstallments(Number(e.target.value))}
              className="h-11 rounded-md border border-input bg-transparent px-3 text-base md:text-sm"
            >
              {PARTS.map((n) => (
                <option key={n} value={n}>
                  {n === 1 ? 'À vista' : `${n}x`}
                </option>
              ))}
            </select>
          </div>
          <Button type="submit" variant="outline" className="h-11 px-4" disabled={!price.trim()}>
            Ver
          </Button>
        </form>
      )}
      {error && <ErrorState message={error.message} onRetry={() => void refetch()} />}
      {answer.error && <ErrorState message={answer.error.message} onRetry={() => void answer.refetch()} />}
      {question && !answer.error && answer.data?.income_known && <Answer data={answer.data} />}
    </section>
  )
}

const TITLES = { fits: 'Cabe.', tight: 'Cabe, mas aperta.', short: 'Ainda não cabe.', unknown: '' }

function Answer({ data }: { data: Outlook }) {
  const bought = data.months.filter((m) => m.purchase_cents > 0)
  const lowest = bought.reduce((a, b) => (b.after_cents < a.after_cents ? b : a), bought[0])
  if (!data.verdict || !lowest || data.price_cents === null) return null
  const short = data.verdict === 'short'
  const how = data.installments === 1 ? 'à vista' : `em ${data.installments}x`
  return (
    <output className="flex flex-col gap-2 border-t pt-4 text-sm tabular-nums">
      <span className="font-medium">
        {TITLES[data.verdict]}{' '}
        <span className="font-normal text-muted-foreground">
          {formatCents(data.price_cents)} {how}
        </span>
      </span>
      <span>
        {short
          ? `Em ${formatMonth(lowest.month)} faltariam ${formatCents(-lowest.after_cents)}.`
          : `No mês mais justo, ${formatMonth(lowest.month)}, sobrariam ${formatCents(lowest.after_cents)}.`}
      </span>
      {data.saved_by && <span>Juntando o que sobra, dá para pagar à vista em {formatMonth(data.saved_by)}.</span>}
      {data.split_in !== null && <span>Sem juros, caberia em {data.split_in}x.</span>}
      {data.reserve_percent !== null && (
        <span className="text-xs text-muted-foreground">Equivale a {data.reserve_percent}% da sua reserva.</span>
      )}
      <span className="text-xs text-muted-foreground">{basis(data)}</span>
    </output>
  )
}

/** De onde veio a conta, para dar para conferir. */
function basis(data: Outlook): string {
  const income = data.income_guessed ? 'o que costuma entrar' : 'suas receitas fixas'
  const usual = data.usual_months ? ', o gasto médio do dia a dia' : ''
  const missing = data.usual_months ? '' : ' Ainda sem um mês completo de gastos: o dia a dia ficou de fora.'
  return `Previsão com ${income}, as contas fixas${usual}, as parcelas e o dinheiro adiantado no cartão. Nada foi lançado.${missing}`
}
