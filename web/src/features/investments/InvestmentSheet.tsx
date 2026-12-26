import { X } from 'lucide-react'
import { useState, type FormEvent, type ReactNode } from 'react'
import type { Investment } from '@/api/client'
import { ConfirmButton } from '@/components/ConfirmButton'
import { FormSheet } from '@/components/FormSheet'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group'
import { formatDue, todayISO } from '@/lib/dates'
import { centsToInput, formatCents } from '@/lib/money'
import { InvestmentForm } from './InvestmentForm'
import { termsOf } from './terms'
import { useInvest } from './useInvestments'

export function InvestmentSheet({ item, onClose }: { item: Investment | null; onClose: () => void }) {
  return (
    <FormSheet
      open={item !== null}
      onClose={onClose}
      title={item?.name ?? ''}
      description={item ? `${formatCents(item.value_cents)}${item.estimated ? ', estimado' : ''} · ${termsOf(item)}` : ''}
    >
      {item && <Detail key={item.id} item={item} onClose={onClose} />}
    </FormSheet>
  )
}

function Detail({ item, onClose }: { item: Investment; onClose: () => void }) {
  const remove = useInvest('/api/investimentos/remover')
  return (
    <div className="flex flex-col gap-4">
      <RealForm item={item} onClose={onClose} />
      <Section title="Coloquei ou retirei">
        <MoveForm item={item} onClose={onClose} />
      </Section>
      <Section title={item.plan && item.plan.own_cents + item.plan.company_cents > 0 ? 'Aporte automático · ligado' : 'Aporte automático'}>
        <PlanForm item={item} onClose={onClose} />
      </Section>
      <Section title="Movimentos">
        <Moves item={item} />
      </Section>
      <Section title="Corrigir os dados">
        <InvestmentForm item={item} onDone={onClose} />
      </Section>
      <ConfirmButton label="Apagar" title={`Apagar “${item.name}”?`} onConfirm={() => remove.mutate({ id: item.id }, { onSuccess: onClose })}>
        Some daqui com todo o histórico. No banco, nada muda.
      </ConfirmButton>
    </div>
  )
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <details className="rounded-[var(--radius)] border bg-card">
      <summary className="flex min-h-11 cursor-pointer items-center px-4 text-sm font-medium">{title}</summary>
      <div className="border-t p-4">{children}</div>
    </details>
  )
}

const CHOICE = 'h-10 flex-1 data-[state=on]:bg-accent data-[state=on]:text-accent-foreground'

type ChoiceProps<T extends string> = { label: string; value: T; options: [T, string][]; onChange: (value: T) => void }

function Choice<T extends string>({ label, value, options, onChange }: ChoiceProps<T>) {
  return (
    <ToggleGroup type="single" variant="outline" spacing={0} value={value} onValueChange={(next) => next && onChange(next as T)} className="w-full" aria-label={label}>
      {options.map(([key, text]) => (
        <ToggleGroupItem key={key} value={key} className={CHOICE}>
          {text}
        </ToggleGroupItem>
      ))}
    </ToggleGroup>
  )
}

/** O número de verdade corrige a estimativa. */
function RealForm({ item, onClose }: { item: Investment; onClose: () => void }) {
  const [what, setWhat] = useState<'balance' | 'earned'>('balance')
  const [amount, setAmount] = useState('')
  const [date, setDate] = useState(todayISO())
  const save = useInvest('/api/investimentos/atualizar')
  return (
    <form
      onSubmit={(event: FormEvent) => {
        event.preventDefault()
        save.mutate({ investment: String(item.id), [what]: amount, date }, { onSuccess: onClose })
      }}
      className="flex flex-col gap-4"
    >
      <Choice
        label="O que informar"
        value={what}
        options={[
          ['balance', 'Saldo no banco'],
          ['earned', 'Quanto rendeu'],
        ]}
        onChange={setWhat}
      />
      <AmountAndDate id="real" label={what === 'balance' ? 'Saldo que aparece (R$)' : 'Rendeu desde o último (R$)'} amount={amount} onAmount={setAmount} date={date} onDate={setDate} />
      <Button type="submit" className="h-11" disabled={save.isPending || !amount.trim()}>
        Atualizar com o valor real
      </Button>
    </form>
  )
}

type AmountProps = { id: string; label: string; amount: string; onAmount: (value: string) => void; date: string; onDate: (value: string) => void }

function AmountAndDate({ id, label, amount, onAmount, date, onDate }: AmountProps) {
  return (
    <div className="grid grid-cols-2 items-end gap-3">
      <div className="flex min-w-0 flex-col gap-2">
        <Label htmlFor={`${id}-amount`}>{label}</Label>
        <Input id={`${id}-amount`} inputMode="decimal" autoComplete="off" placeholder="0,00" required value={amount} onChange={(e) => onAmount(e.target.value)} className="h-11 tabular-nums" />
      </div>
      <div className="flex min-w-0 flex-col gap-2">
        <Label htmlFor={`${id}-date`}>Dia</Label>
        <Input id={`${id}-date`} type="date" max={todayISO()} required value={date} onChange={(e) => onDate(e.target.value)} className="h-11 tabular-nums" />
      </div>
    </div>
  )
}

function MoveForm({ item, onClose }: { item: Investment; onClose: () => void }) {
  const [kind, setKind] = useState<'own' | 'withdraw' | 'company'>('own')
  const [amount, setAmount] = useState('')
  const [date, setDate] = useState(todayISO())
  const save = useInvest('/api/investimentos/movimentar')
  return (
    <form
      onSubmit={(event: FormEvent) => {
        event.preventDefault()
        save.mutate({ investment: String(item.id), kind, amount, date }, { onSuccess: onClose })
      }}
      className="flex flex-col gap-4"
    >
      <Choice
        label="Movimento"
        value={kind}
        options={[
          ['own', 'Coloquei'],
          ['withdraw', 'Retirei'],
          ...(item.kind === 'pension' ? [['company', 'Empresa pôs'] as ['company', string]] : []),
        ]}
        onChange={setKind}
      />
      <AmountAndDate id="move" label="Valor (R$)" amount={amount} onAmount={setAmount} date={date} onDate={setDate} />
      <Button type="submit" variant="outline" className="h-11" disabled={save.isPending || !amount.trim()}>
        Registrar
      </Button>
    </form>
  )
}

function PlanForm({ item, onClose }: { item: Investment; onClose: () => void }) {
  const [own, setOwn] = useState(item.plan ? centsToInput(item.plan.own_cents) : '')
  const [company, setCompany] = useState(item.plan ? centsToInput(item.plan.company_cents) : '')
  const [day, setDay] = useState(String(item.plan?.day ?? 5))
  const save = useInvest('/api/investimentos/aporte_automatico')
  const send = (values: { own: string; company: string }) => save.mutate({ id: item.id, day: Number(day), ...values }, { onSuccess: onClose })
  return (
    <form
      onSubmit={(event: FormEvent) => {
        event.preventDefault()
        send({ own: own.trim() || '0', company: company.trim() || '0' })
      }}
      className="flex flex-col gap-4"
    >
      <div className="grid grid-cols-2 items-end gap-3">
        <div className="flex min-w-0 flex-col gap-2">
          <Label htmlFor="plan-own">Eu, por mês (R$)</Label>
          <Input id="plan-own" inputMode="decimal" placeholder="0,00" value={own} onChange={(e) => setOwn(e.target.value)} className="h-11 tabular-nums" />
        </div>
        {(item.kind === 'pension' || company !== '') && (
          <div className="flex min-w-0 flex-col gap-2">
            <Label htmlFor="plan-company">A empresa, por mês (R$)</Label>
            <Input id="plan-company" inputMode="decimal" placeholder="0,00" value={company} onChange={(e) => setCompany(e.target.value)} className="h-11 tabular-nums" />
          </div>
        )}
        <div className="flex min-w-0 flex-col gap-2">
          <Label htmlFor="plan-day">Dia do mês</Label>
          <Input id="plan-day" type="number" inputMode="numeric" min={1} max={31} required value={day} onChange={(e) => setDay(e.target.value)} className="h-11 tabular-nums" />
        </div>
      </div>
      <p className="text-xs text-muted-foreground">O Jarvis só acompanha: soma sozinho todo mês, de amanhã em diante. Se o valor mudar, o passado fica como foi.</p>
      <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-between">
        {item.plan && item.plan.own_cents + item.plan.company_cents > 0 && (
          <Button type="button" variant="outline" className="h-11 sm:h-10" disabled={save.isPending} onClick={() => send({ own: '0', company: '0' })}>
            Parar
          </Button>
        )}
        <Button type="submit" variant="outline" className="h-11 sm:ml-auto sm:h-10" disabled={save.isPending || !(own.trim() || company.trim())}>
          Salvar o aporte
        </Button>
      </div>
    </form>
  )
}

const MOVE: Record<Investment['moves'][number]['kind'], string> = {
  own: 'Coloquei',
  company: 'A empresa pôs',
  withdraw: 'Retirei',
  balance: 'Saldo real',
}

function Moves({ item }: { item: Investment }) {
  const remove = useInvest('/api/investimentos/remover_movimento')
  const today = todayISO()
  return (
    <ul aria-label="Movimentos" className="-my-2 divide-y">
      {item.moves.map((move, i) => (
        <li key={move.id ?? `auto-${i}`} className="flex min-h-11 items-center justify-between gap-3 py-1 text-sm">
          <span className="min-w-0">
            {MOVE[move.kind]}
            <span className="block text-xs text-muted-foreground">
              {formatDue(move.date, today)}
              {move.id === null && ' · automático'}
            </span>
          </span>
          <span className="flex shrink-0 items-center gap-1 tabular-nums">
            {formatCents(move.amount_cents)}
            {move.id !== null && (
              <Button type="button" variant="ghost" size="icon" className="size-10 text-muted-foreground" disabled={remove.isPending} aria-label={`Apagar ${MOVE[move.kind]} de ${formatDue(move.date, today)}`} onClick={() => move.id !== null && remove.mutate({ id: move.id })}>
                <X className="size-4" aria-hidden />
              </Button>
            )}
          </span>
        </li>
      ))}
    </ul>
  )
}
