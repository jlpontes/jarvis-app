import { useState, type FormEvent } from 'react'
import type { AccountLine, AccountPreview } from '@/api/client'
import { ErrorState, LoadingRows } from '@/components/StatusViews'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { formatCents } from '@/lib/money'
import { useAccountPreview, useImportAccount } from './useAccounts'

type Props = { file: File; onSaved: () => void }

/** O que o extrato tem, antes de gravar. A pessoa pode trocar o que conta e o que não conta. */
export function AccountPreviewForm({ file, onSaved }: Props) {
  const preview = useAccountPreview(file)
  if (preview.isError) return <ErrorState message={preview.error.message} onRetry={() => void preview.refetch()} />
  if (!preview.data) return <LoadingRows label="Lendo o extrato…" />
  return <Form file={file} data={preview.data} onSaved={onSaved} />
}

const WHY: Record<AccountLine['kind'], string> = {
  counts: '',
  card: 'as compras vêm da fatura',
  saved: 'só mudou de lugar',
  own: 'entre contas suas',
}

const dayMonth = (iso: string) => `${iso.slice(8)}/${iso.slice(5, 7)}`
const sum = (lines: AccountLine[]) => Math.abs(lines.reduce((total, line) => total + line.amount_cents, 0))

function Form({ file, data, onSaved }: Props & { data: AccountPreview }) {
  const [account, setAccount] = useState(data.account)
  const [flip, setFlip] = useState<ReadonlySet<number>>(new Set())
  const [apart, setApart] = useState<ReadonlySet<number>>(new Set()) // "não é o mesmo lançamento"
  const save = useImportAccount()

  const fresh = data.lines.filter((line) => line.state === 'new')
  const known = data.lines.filter((line) => line.state === 'known')
  const guessed = data.lines.filter((line) => line.guessed)
  const before = data.lines.length - fresh.length - known.length
  const enters = (line: AccountLine) => (line.kind === 'counts') !== flip.has(line.index)
  const entering = [...fresh.filter(enters), ...[...known, ...guessed].filter((line) => line.kind === 'counts' && apart.has(line.index))]
  const same = { apart, onToggle: (index: number) => setApart(toggled(apart, index)) }
  const lists = { fresh, enters, onToggle: (index: number) => setFlip(toggled(flip, index)) }

  const submit = (event: FormEvent) => {
    event.preventDefault()
    save.mutate({ file, account, flip: [...flip], apart: [...apart] }, { onSuccess: onSaved })
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-5">
      <div className="flex flex-col gap-2">
        <Label htmlFor="account-name">Conta</Label>
        <Input id="account-name" value={account} maxLength={40} required onChange={(e) => setAccount(e.target.value)} className="h-11" />
      </div>
      <div className="rounded-[var(--radius)] border bg-card p-4">
        <dl className="grid grid-cols-2 gap-3">
          <div>
            <dt className="text-xs text-muted-foreground">Entrou</dt>
            <dd className="text-lg font-semibold tracking-tight tabular-nums">
              {formatCents(sum(entering.filter((line) => line.amount_cents > 0)))}
            </dd>
          </div>
          <div>
            <dt className="text-xs text-muted-foreground">Saiu</dt>
            <dd className="text-lg font-semibold tracking-tight tabular-nums">
              {formatCents(sum(entering.filter((line) => line.amount_cents < 0)))}
            </dd>
          </div>
        </dl>
        <p className="mt-2 text-xs text-muted-foreground">
          De {dayMonth(data.first_day)} a {dayMonth(data.last_day)}, {news(entering.length)}.{before > 0 && ` ${already(before)}`}
        </p>
      </div>
      {data.skipped.length > 0 && (
        <p className="text-sm text-muted-foreground">
          Sem data, ou ainda por acontecer, ficaram de fora: <span className="text-foreground">{data.skipped.slice(0, 5).join(', ')}</span>
          {data.skipped.length > 5 && ` e mais ${data.skipped.length - 5}`}.
        </p>
      )}
      <Button type="submit" className="h-11" disabled={save.isPending || !account.trim() || (before === data.lines.length && apart.size === 0)}>
        {save.isPending ? 'Gravando…' : 'Gravar o extrato'}
      </Button>
      <Choices {...lists} title="Entra em Finanças" counts />
      <Choices {...lists} title="Fica de fora" counts={false}>
        Pagamento de fatura e aplicação não são gasto novo. Se você não traz a fatura desse cartão, marque o pagamento.
      </Choices>
      <Same {...same} title="Você já tinha lançado" lines={known}>
        Desmarque se não for o mesmo: aí a linha do banco entra também.
      </Same>
      <Same {...same} title="Parecem já ter vindo" lines={guessed}>
        Têm o dia e o valor de um extrato que já está aqui. Desmarque o que for novo.
      </Same>
    </form>
  )
}

function toggled(set: ReadonlySet<number>, index: number): ReadonlySet<number> {
  const next = new Set(set)
  if (!next.delete(index)) next.add(index)
  return next
}

function news(count: number): string {
  if (count === 0) return 'nada novo para lançar'
  return count === 1 ? '1 lançamento novo' : `${count} lançamentos novos`
}

function already(count: number): string {
  return count === 1 ? '1 linha já tinha vindo antes.' : `${count} linhas já tinham vindo antes.`
}

type ChoicesProps = {
  title: string
  fresh: AccountLine[]
  counts: boolean
  enters: (line: AccountLine) => boolean
  onToggle: (index: number) => void
  children?: string
}

/** As linhas ficam na lista em que vieram, mesmo trocadas: nada foge do dedo. */
function Choices({ title, fresh, counts, enters, onToggle, children }: ChoicesProps) {
  const lines = fresh.filter((line) => (line.kind === 'counts') === counts)
  if (lines.length === 0) return null
  return (
    <details open={lines.length <= 12} className="rounded-[var(--radius)] border bg-card">
      <summary className="flex min-h-11 cursor-pointer items-center px-4 text-sm font-medium">
        {title} · {lines.length}
      </summary>
      {children && <p className="px-4 pb-3 text-xs text-muted-foreground">{children}</p>}
      <ul aria-label={title} className="divide-y border-t">
        {lines.map((line) => (
          <li key={line.index}>
            <Label className="flex min-h-12 items-center gap-3 px-4 py-2 text-sm leading-snug font-normal">
              <Checkbox checked={enters(line)} onCheckedChange={() => onToggle(line.index)} className="size-5 shrink-0" />
              <span className="min-w-0 flex-1">
                <span className="block break-words">{line.description}</span>
                <span className="block text-xs text-muted-foreground">
                  {dayMonth(line.date)} · {counts ? line.category : WHY[line.kind]}
                </span>
              </span>
              <span className="shrink-0 tabular-nums">{formatCents(line.amount_cents)}</span>
            </Label>
          </li>
        ))}
      </ul>
    </details>
  )
}

type SameProps = {
  title: string
  lines: AccountLine[]
  apart: ReadonlySet<number>
  onToggle: (index: number) => void
  children: string
}

/** Linhas que o Jarvis acha que já estão aqui. A pessoa pode dizer que não. */
function Same({ title, lines, apart, onToggle, children }: SameProps) {
  if (lines.length === 0) return null
  return (
    <details className="rounded-[var(--radius)] border bg-card">
      <summary className="flex min-h-11 cursor-pointer items-center px-4 text-sm font-medium">
        {title} · {lines.length}
      </summary>
      <p className="px-4 pb-3 text-xs text-muted-foreground">{children}</p>
      <ul aria-label={title} className="divide-y border-t">
        {lines.map((line) => (
          <li key={line.index}>
            <Label className="flex min-h-12 items-center gap-3 px-4 py-2 text-sm leading-snug font-normal">
              <Checkbox checked={!apart.has(line.index)} onCheckedChange={() => onToggle(line.index)} className="size-5 shrink-0" />
              <span className="min-w-0 flex-1">
                <span className="block break-words">{line.known_as ?? line.description}</span>
                <span className="block text-xs break-words text-muted-foreground">
                  {dayMonth(line.date)}
                  {line.known_as && ` · no banco: ${line.description}`}
                </span>
              </span>
              <span className="shrink-0 tabular-nums">{formatCents(line.amount_cents)}</span>
            </Label>
          </li>
        ))}
      </ul>
    </details>
  )
}
