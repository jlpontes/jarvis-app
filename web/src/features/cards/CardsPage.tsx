import { ChevronLeft, Upload } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router'
import type { CardsOverview, Insight, MerchantTotal, Statement } from '@/api/client'
import { ConfirmButton } from '@/components/ConfirmButton'
import { EmptyState, ErrorState, LoadingRows } from '@/components/StatusViews'
import { Button } from '@/components/ui/button'
import { Select } from '@/components/ui/select'
import { CategoryBars } from '@/features/finance/CategoryBars'
import { formatMonth } from '@/lib/dates'
import { formatCents } from '@/lib/money'
import { useLinkRequest } from '@/lib/useLinkRequest'
import { ACCEPTED, clearWaiting, handOver, isPdf, waitingFile } from './incoming'
import { PlaceSheet } from './PlaceSheet'
import { PreviewSheet } from './PreviewSheet'
import { TotalSheet } from './TotalSheet'
import { useCards, useRemoveStatement } from './useCards'
import { useInboxFile } from './useInboxFile'

const HEADING = 'mb-2 text-xs font-semibold tracking-wider text-muted-foreground uppercase'
const PLACES = 8

const dayMonth = (iso: string) => `${iso.slice(8)}/${iso.slice(5, 7)}`
const fullDay = (iso: string) => `${dayMonth(iso)}/${iso.slice(0, 4)}`

export function CardsPage() {
  const [chosen, setChosen] = useState<number | null>(null)
  const [file, setFile] = useState<File | null>(waitingFile)
  useEffect(clearWaiting, [])
  const inbox = useInboxFile()
  const navigate = useNavigate()
  useLinkRequest((params) => {
    const name = params.get('entrada')
    if (name) inbox.open.mutate(name, { onSuccess: setFile })
  })
  const input = useRef<HTMLInputElement>(null)
  const cards = useCards(chosen)
  const data = cards.data

  return (
    <section className="flex flex-col gap-6">
      <header className="flex items-center gap-1">
        <Button asChild variant="ghost" size="icon" className="-ml-3 size-11">
          <Link to="/financas" aria-label="Voltar para Finanças">
            <ChevronLeft className="size-5" aria-hidden />
          </Link>
        </Button>
        <h1 className="flex-1 text-xl font-semibold tracking-tight">Faturas</h1>
        <Button className="h-11 gap-1.5 px-4" onClick={() => input.current?.click()}>
          <Upload className="size-5" aria-hidden />
          Trazer fatura
        </Button>
        <input
          ref={input}
          type="file"
          accept={ACCEPTED}
          aria-label="Arquivo da fatura"
          className="hidden"
          onChange={(event) => {
            const picked = event.target.files?.[0] ?? null
            event.target.value = '' // escolher o mesmo arquivo de novo também conta
            if (!picked || !isPdf(picked)) return setFile(picked)
            handOver(picked) // pode ter senha, ou nem ser fatura
            void navigate('/arquivo')
          }}
        />
      </header>

      {cards.isPending && <LoadingRows />}
      {cards.isError && <ErrorState message={cards.error.message} onRetry={() => void cards.refetch()} />}
      {data && !data.current && (
        <EmptyState title="Nenhuma fatura por aqui ainda.">
          No app do banco, baixe a fatura em PDF, CSV, OFX ou Excel (.xlsx) e traga o arquivo. Ele fica só neste computador.
        </EmptyState>
      )}
      {data?.current && <Overview data={data} current={data.current} onChoose={setChosen} />}

      <PreviewSheet
        file={file}
        onClose={() => setFile(null)}
        onSaved={(id) => {
          if (file) inbox.putAway(file)
          setFile(null)
          if (id === 'account') void navigate('/extrato')
          else setChosen(id)
        }}
      />
    </section>
  )
}

type OverviewProps = { data: CardsOverview; current: Statement; onChoose: (id: number | null) => void }

function Overview({ data, current, onChoose }: OverviewProps) {
  const [place, setPlace] = useState<MerchantTotal | null>(null)
  const remove = useRemoveStatement()
  return (
    <>
      {data.statements.length > 1 && (
        <Select aria-label="Fatura" value={current.id} onChange={(e) => onChoose(Number(e.target.value))}>
          {data.statements.map((s) => (
            <option key={s.id} value={s.id}>
              {s.card}, vence {fullDay(s.due_date)} · {formatCents(s.total_cents)}
            </option>
          ))}
        </Select>
      )}
      <Totals current={current} />
      <Insights title="Vale atenção" items={data.insights.filter((i) => i.group === 'attention')} />
      <Insights title="Talvez dê para cortar" items={data.insights.filter((i) => i.group === 'review')} />
      <Upcoming data={data} />
      <div>
        <h2 className={HEADING}>Por categoria</h2>
        <CategoryBars categories={current.categories} />
      </div>
      <Places places={current.merchants} onOpen={setPlace} />
      <div>
        <ConfirmButton
          label="Apagar esta fatura"
          title={`Apagar a fatura ${current.card} de ${fullDay(current.due_date)}?`}
          onConfirm={() => remove.mutate(current.id, { onSuccess: () => onChoose(null) })}
        >
          Os lançamentos que ela criou em Finanças também somem. O que você lançou à mão fica.
        </ConfirmButton>
      </div>
      <PlaceSheet place={place} onClose={() => setPlace(null)} />
    </>
  )
}

function Totals({ current }: { current: Statement }) {
  const [fixing, setFixing] = useState(false)
  const gap = current.total_cents - current.counted_cents
  const parts = [
    { label: 'Seu gasto', cents: current.spent_cents },
    { label: 'Dinheiro adiantado', cents: current.loan_cents },
    { label: 'Não é gasto seu', cents: current.aside_cents },
    { label: 'Diferença para o banco', cents: gap },
  ].filter((row) => row.cents !== 0)
  return (
    <div className="rounded-[var(--radius)] border bg-card p-4">
      <p className="text-xs text-muted-foreground">
        {current.card} · vence {fullDay(current.due_date)}
      </p>
      <div className="flex items-center justify-between gap-3">
        <p className="text-2xl font-semibold tracking-tight tabular-nums">{formatCents(current.total_cents)}</p>
        <button type="button" onClick={() => setFixing(true)} className="-my-2 min-h-11 rounded-md text-sm font-medium text-primary underline-offset-4 hover:underline">
          {current.checked ? 'Corrigir total' : 'Conferir com o banco'}
        </button>
      </div>
      <p className="text-xs text-muted-foreground">
        a pagar, com compras de {dayMonth(current.first_day)} a {dayMonth(current.last_day)}
        {current.checked ? (gap === 0 ? '. Confere com o banco.' : '. É o total do banco.') : '. É a soma do arquivo, ainda sem conferir.'}
      </p>
      {parts.length > 1 && (
        <>
          <dl aria-label="O que forma o total" className="mt-3 flex flex-col gap-1 border-t pt-3 text-sm">
            {parts.map(({ label, cents }) => (
              <div key={label} className="flex justify-between gap-3 text-muted-foreground">
                <dt>{label}</dt>
                <dd className="tabular-nums">{formatCents(cents)}</dd>
              </div>
            ))}
          </dl>
          <p className="mt-2 text-xs text-muted-foreground">Em Finanças entra só o seu gasto.</p>
        </>
      )}
      {gap !== 0 && <Clues clues={current.clues} />}
      {current.pending_cents > 0 && gap !== current.pending_cents && (
        <p className="mt-2 text-xs text-muted-foreground">
          O arquivo também traz {formatCents(current.pending_cents)} do mês anterior, que não estão no total. Se ainda não pagou, são{' '}
          {formatCents(current.total_cents + current.pending_cents)} ao todo.
        </p>
      )}
      <TotalSheet statement={fixing ? current : null} onClose={() => setFixing(false)} />
    </div>
  )
}

/** De onde pode vir a diferença entre o banco e o arquivo. */
function Clues({ clues }: { clues: string[] }) {
  return (
    <div className="mt-3 border-t pt-3 text-sm">
      <p className="font-medium">De onde pode vir a diferença</p>
      {clues.length > 0 ? (
        <ul aria-label="De onde pode vir a diferença" className="mt-1 flex flex-col gap-1 text-muted-foreground">
          {clues.map((clue) => (
            <li key={clue} className="break-words">
              {clue}
            </li>
          ))}
        </ul>
      ) : (
        <p className="mt-1 text-muted-foreground">Nenhuma linha explica sozinha. Se a fatura ainda está aberta, baixe o arquivo de novo e traga: só o que mudou é atualizado.</p>
      )}
    </div>
  )
}

function Insights({ title, items }: { title: string; items: Insight[] }) {
  if (items.length === 0) return null
  return (
    <div>
      <h2 className={HEADING}>{title}</h2>
      <ul aria-label={title} className="divide-y rounded-[var(--radius)] border bg-card">
        {items.map((item) => (
          <li key={item.title} className="px-4 py-3">
            <p className="text-sm font-medium">{item.title}</p>
            <p className="text-sm text-muted-foreground">{item.detail}</p>
          </li>
        ))}
      </ul>
    </div>
  )
}

function Upcoming({ data }: { data: CardsOverview }) {
  if (data.upcoming.length === 0) return null
  const most = Math.max(...data.upcoming.map((m) => m.total_cents), 1)
  return (
    <div>
      <h2 className={HEADING}>Próximas faturas, já comprometido</h2>
      <div className="flex flex-col gap-3 rounded-[var(--radius)] border bg-card p-4">
        <ul aria-label="Próximas faturas" className="flex flex-col gap-2.5">
          {data.upcoming.map((m) => (
            <li key={m.month} className="flex flex-col gap-1">
              <span className="flex justify-between gap-3 text-sm">
                <span className="first-letter:uppercase">{formatMonth(m.month)}</span>
                <span className="tabular-nums">{formatCents(m.total_cents)}</span>
              </span>
              <span aria-hidden className="block h-1.5 overflow-hidden rounded-full bg-muted">
                <span className="block h-full rounded-full bg-primary/60" style={{ width: `${(m.total_cents / most) * 100}%` }} />
              </span>
            </li>
          ))}
        </ul>
        <p className="text-xs text-muted-foreground">Previsão só com as parcelas que já existem, pelo mês do vencimento. Compras novas entram por cima.</p>
      </div>
      <details className="mt-2 rounded-[var(--radius)] border bg-card">
        <summary className="flex min-h-11 cursor-pointer items-center px-4 text-sm font-medium">Parcelamentos abertos · {data.plans.length}</summary>
        <ul className="divide-y border-t">
          {data.plans.map((plan, i) => (
            <li key={i} className="flex items-baseline justify-between gap-3 px-4 py-2.5 text-sm">
              <span className="min-w-0">
                <span className="block truncate">{plan.name}</span>
                <span className="block text-xs text-muted-foreground tabular-nums">
                  {plan.installment} de {plan.installments} · {formatCents(plan.amount_cents)} · até {plan.last_month.slice(5)}/{plan.last_month.slice(0, 4)}
                </span>
              </span>
              <span className="shrink-0 text-right">
                <span className="block tabular-nums">{formatCents(plan.remaining_cents)}</span>
                <span className="block text-xs text-muted-foreground">falta</span>
              </span>
            </li>
          ))}
        </ul>
      </details>
    </div>
  )
}

const KIND: Partial<Record<MerchantTotal['kind'], string>> = { loan: 'dinheiro adiantado', aside: 'não é gasto seu' }

function Places({ places, onOpen }: { places: MerchantTotal[]; onOpen: (place: MerchantTotal) => void }) {
  const [all, setAll] = useState(false)
  const shown = all ? places : places.slice(0, PLACES)
  return (
    <div>
      <h2 className={HEADING}>Onde foi</h2>
      <ul aria-label="Onde foi" className="divide-y rounded-[var(--radius)] border bg-card">
        {shown.map((place) => (
          <li key={`${place.merchant} ${place.kind}`}>
            <button
              type="button"
              onClick={() => onOpen(place)}
              className="flex min-h-14 w-full items-center justify-between gap-3 rounded-md px-4 py-2 text-left outline-none hover:bg-muted/50 focus-visible:ring-2 focus-visible:ring-ring"
            >
              <span className="min-w-0">
                <span className="block text-sm break-words">{place.name}</span>
                <span className="block text-xs text-muted-foreground">
                  {KIND[place.kind] ?? place.category}
                  {place.count > 1 && ` · ${place.count} vezes`}
                </span>
              </span>
              <span className="shrink-0 text-sm font-medium tabular-nums">{formatCents(place.total_cents)}</span>
            </button>
          </li>
        ))}
      </ul>
      <div className="mt-2 flex items-center justify-between gap-3">
        <p className="text-xs text-muted-foreground">Toque num lugar para corrigir a categoria. O Jarvis aprende.</p>
        {places.length > PLACES && (
          <button type="button" onClick={() => setAll(!all)} className="shrink-0 rounded-md py-2 text-sm font-medium text-primary underline-offset-4 hover:underline">
            {all ? 'Mostrar menos' : `Ver os ${places.length}`}
          </button>
        )}
      </div>
    </div>
  )
}
