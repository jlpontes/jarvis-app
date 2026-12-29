import { useState, type FormEvent } from 'react'
import type { CardItem, CardPreview } from '@/api/client'
import { FormSheet } from '@/components/FormSheet'
import { ErrorState, LoadingRows } from '@/components/StatusViews'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { AccountPreviewForm } from '@/features/accounts/AccountPreviewForm'
import { todayISO } from '@/lib/dates'
import { formatCents } from '@/lib/money'
import { cn } from '@/lib/utils'
import { useImportStatement, usePreview } from './useCards'

type Props = {
  file: File | null
  onClose: () => void
  /** O número da fatura gravada, ou "account" se o arquivo era o extrato da conta. */
  onSaved: (statement: number | 'account' | null) => void
}

/** Mostra o que o arquivo tem antes de gravar. Quem diz se é fatura ou extrato é o arquivo. */
export function PreviewSheet({ file, onClose, onSaved }: Props) {
  // Se o Jarvis errar o tipo do arquivo, a pessoa diz qual é. A escolha vale só para este arquivo.
  const [said, setSaid] = useState<{ file: File; kind: 'card' | 'account' } | null>(null)
  const kind = said?.file === file ? said?.kind : undefined
  const preview = usePreview(file, kind === 'card')
  const account = kind ? kind === 'account' : preview.data?.account
  return (
    <FormSheet
      open={file !== null}
      onClose={onClose}
      title={account ? 'Conferir o extrato' : 'Conferir a fatura'}
      description={file?.name ?? ''}
    >
      {preview.isError && !account && <ErrorState message={preview.error.message} onRetry={() => void preview.refetch()} />}
      {preview.isPending && !account && <LoadingRows label="Lendo o arquivo…" />}
      {file && account && <AccountPreviewForm file={file} onSaved={() => onSaved('account')} />}
      {file && preview.data && !account && <PreviewForm file={file} data={preview.data} isCard={kind === 'card'} onSaved={onSaved} />}
      {file && !preview.isPending && (
        <button
          type="button"
          onClick={() => setSaid({ file, kind: account ? 'card' : 'account' })}
          className="mt-4 min-h-11 self-start rounded-md text-sm font-medium text-primary underline-offset-4 outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring"
        >
          {account ? 'Não é extrato: é a fatura do cartão' : 'Não é fatura: é o extrato da conta'}
        </button>
      )}
    </FormSheet>
  )
}

const OUTSIDE = new Set<CardItem['kind']>(['payment', 'previous', 'loan', 'aside'])

type FormProps = { file: File; data: CardPreview; isCard: boolean; onSaved: Props['onSaved'] }

function PreviewForm({ file, data, isCard, onSaved }: FormProps) {
  const [card, setCard] = useState(data.card)
  const [due, setDue] = useState(data.due_date ?? '')
  const [remind, setRemind] = useState(true)
  const [bank, setBank] = useState('')
  const save = useImportStatement()
  const payable = due >= todayISO()
  const spending = data.items.filter((i) => !OUTSIDE.has(i.kind))
  const outside = data.items.filter((i) => OUTSIDE.has(i.kind))

  const submit = (event: FormEvent) => {
    event.preventDefault()
    save.mutate(
      { file, card, due_date: due, remind: remind && payable, is_card: isCard, bank_total: bank.trim() || null },
      { onSuccess: ({ data: saved }) => onSaved(saved.current?.id ?? null) },
    )
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-5">
      <div className="grid grid-cols-2 gap-3">
        <div className="flex min-w-0 flex-col gap-2">
          <Label htmlFor="card-name">Cartão</Label>
          <Input id="card-name" value={card} maxLength={40} required onChange={(e) => setCard(e.target.value)} className="h-11" />
        </div>
        <div className="flex min-w-0 flex-col gap-2">
          <Label htmlFor="card-due">Vencimento</Label>
          <Input id="card-due" type="date" value={due} required onChange={(e) => setDue(e.target.value)} className="h-11 tabular-nums" />
        </div>
      </div>
      <div className="rounded-[var(--radius)] border bg-card p-4">
        <p className="text-xs text-muted-foreground">A pagar nesta fatura</p>
        <p className="text-xl font-semibold tracking-tight tabular-nums">{formatCents(data.total_cents)}</p>
        <p className="mt-1 text-xs text-muted-foreground">
          {data.total_cents !== data.spent_cents && `${formatCents(data.spent_cents)} são gasto. `}
          {spending.length === 1 ? '1 linha entra' : `${spending.length} linhas entram`} em Finanças. O que você já tinha lançado não se repete.
        </p>
        <Stated data={data} />
      </div>
      {(data.stated_cents === null || data.stated_cents === undefined) && (
        <div className="flex flex-col gap-2">
          <Label htmlFor="card-bank">Total no app do banco (R$), se quiser conferir</Label>
          <Input id="card-bank" inputMode="decimal" autoComplete="off" value={bank} onChange={(e) => setBank(e.target.value)} className="h-11 tabular-nums" />
          <p className="text-xs text-muted-foreground">Este arquivo não traz o total. Se não bater, o Jarvis procura a linha que explica a diferença.</p>
        </div>
      )}
      {data.repeated.length > 0 && (
        <p className="text-sm text-muted-foreground">
          Você já tinha lançado: <span className="text-foreground">{data.repeated.join(', ')}</span>.
        </p>
      )}
      {data.skipped.length > 0 && (
        <p className="text-sm text-muted-foreground">
          Sem data, ficaram de fora: <span className="text-foreground">{data.skipped.slice(0, 5).join(', ')}</span>
          {data.skipped.length > 5 && ` e mais ${data.skipped.length - 5}`}.
        </p>
      )}
      <Label className={cn('flex min-h-11 items-center gap-3 font-normal', !payable && 'hidden')}>
        <Checkbox checked={remind} onCheckedChange={(value) => setRemind(value === true)} className="size-5" />
        Criar a tarefa de pagar no vencimento
      </Label>
      <Button type="submit" className="h-11" disabled={save.isPending || !card.trim() || !due}>
        {save.isPending ? 'Gravando…' : 'Gravar a fatura'}
      </Button>
      <Lines title="Entra no gasto" items={spending} />
      <Lines title="Fica fora do gasto" items={outside} />
    </form>
  )
}

/** O PDF traz o total escrito: ele prova se todas as linhas foram lidas. */
function Stated({ data }: { data: CardPreview }) {
  if (data.stated_cents === null || data.stated_cents === undefined) return null
  const gap = data.stated_cents - data.total_cents
  if (gap === 0) return <p className="mt-1 text-xs font-medium">Confere com o total escrito na fatura.</p>
  return (
    <p className="mt-2 text-sm">
      A fatura diz {formatCents(data.stated_cents)}: {formatCents(Math.abs(gap))} {gap > 0 ? 'a mais' : 'a menos'} que a soma do que li. O total a pagar
      será o da fatura, mas confira as linhas abaixo.
    </p>
  )
}

function Lines({ title, items }: { title: string; items: CardItem[] }) {
  if (items.length === 0) return null
  return (
    <details className="rounded-[var(--radius)] border bg-card">
      <summary className="flex min-h-11 cursor-pointer items-center px-4 text-sm font-medium">
        {title} · {items.length}
      </summary>
      <ul className="divide-y border-t">
        {items.map((item, i) => (
          <li key={i} className="flex items-baseline justify-between gap-3 px-4 py-2 text-sm">
            <span className="min-w-0">
              <span className="block break-words">{item.title}</span>
              <span className="block text-xs text-muted-foreground">
                {item.date.slice(8)}/{item.date.slice(5, 7)}
                {!OUTSIDE.has(item.kind) && ` · ${item.category}`}
              </span>
            </span>
            <span className="shrink-0 tabular-nums">{formatCents(item.amount_cents)}</span>
          </li>
        ))}
      </ul>
    </details>
  )
}
