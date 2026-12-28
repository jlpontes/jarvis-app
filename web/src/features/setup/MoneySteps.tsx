import { useState, type FormEvent } from 'react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { BillSheet } from '@/features/finance/BillSheet'
import { usePlanning, useOverview } from '@/features/finance/usePlanning'
import { addMonths, todayISO } from '@/lib/dates'
import { formatCents } from '@/lib/money'
import { plain } from '@/lib/text'

const COMMON = ['Aluguel', 'Internet', 'Luz', 'Celular', 'Faculdade', 'Academia', 'Condomínio', 'Streaming']

export function IncomeStep({ onDone }: { onDone: () => void }) {
  const [salary, setSalary] = useState(false)
  return (
    <div className="flex flex-col gap-3">
      <BillFields name="Salário" kind="income" amountLabel="Quanto cai na conta (R$)" onSaved={onDone} />
      <Button type="button" variant="outline" className="h-11 self-start" onClick={() => setSalary(true)}>
        Calcular do salário bruto
      </Button>
      <BillSheet target={salary ? 'salary' : null} onClose={() => setSalary(false)} onSaved={onDone} />
    </div>
  )
}

/** Uma conta por vez; as que já existem ficam à vista. */
export function BillsStep({ onSaved }: { onSaved: () => void }) {
  const [name, setName] = useState('')
  // No mês que vem: uma conta cadastrada depois do vencimento só começa a valer lá.
  const bills = (useOverview(addMonths(todayISO().slice(0, 7), 1)).data?.bills ?? []).filter((bill) => bill.kind === 'expense')
  const known = new Set(bills.map((bill) => plain(bill.name)))
  return (
    <div className="flex flex-col gap-4">
      {bills.length > 0 && (
        <ul aria-label="Contas cadastradas" className="text-sm text-muted-foreground tabular-nums">
          {bills.map((bill) => (
            <li key={bill.id}>
              {bill.name}: {formatCents(bill.amount_cents)}, dia {bill.day}
            </li>
          ))}
        </ul>
      )}
      <div className="flex flex-wrap gap-2">
        {COMMON.filter((common) => !known.has(plain(common))).map((common) => (
          <Button key={common} type="button" variant={name === common ? 'default' : 'outline'} className="h-11 rounded-full px-4" onClick={() => setName(common)}>
            {common}
          </Button>
        ))}
      </div>
      <div className="flex flex-col gap-2">
        <Label htmlFor="step-bill">Nome da conta</Label>
        <Input id="step-bill" value={name} maxLength={80} onChange={(e) => setName(e.target.value)} className="h-11" />
      </div>
      <BillFields
        name={name}
        kind="expense"
        amountLabel="Valor (R$)"
        onSaved={() => {
          setName('')
          onSaved()
        }}
      />
    </div>
  )
}

type FieldsProps = { name: string; kind: 'income' | 'expense'; amountLabel: string; onSaved: () => void }

function BillFields({ name, kind, amountLabel, onSaved }: FieldsProps) {
  const [amount, setAmount] = useState('')
  const [day, setDay] = useState('')
  const add = usePlanning('/api/planejamento/nova_conta')
  const saved = () => {
    setAmount('')
    setDay('')
    onSaved()
  }
  const submit = (event: FormEvent) => {
    event.preventDefault()
    add.mutate({ name, kind, amount, day: Number(day), on_card: false }, { onSuccess: saved })
  }
  return (
    <form onSubmit={submit} className="flex flex-wrap items-end gap-3">
      <div className="flex min-w-40 flex-1 flex-col gap-2">
        <Label htmlFor={`step-amount-${kind}`}>{amountLabel}</Label>
        <Input id={`step-amount-${kind}`} inputMode="decimal" required value={amount} onChange={(e) => setAmount(e.target.value)} className="h-11 tabular-nums" />
      </div>
      <div className="flex w-24 flex-col gap-2">
        <Label htmlFor={`step-day-${kind}`}>Dia</Label>
        <Input id={`step-day-${kind}`} type="number" inputMode="numeric" min={1} max={31} required value={day} onChange={(e) => setDay(e.target.value)} className="h-11 tabular-nums" />
      </div>
      <Button type="submit" className="h-11 px-5" disabled={add.isPending || !name.trim() || !amount.trim() || !day}>
        Salvar
      </Button>
    </form>
  )
}

export function ReserveStep({ onDone }: { onDone: () => void }) {
  const [reserve, setReserve] = useState('')
  const save = usePlanning('/api/planejamento/atualizar_liberdade')
  const submit = (event: FormEvent) => {
    event.preventDefault()
    save.mutate({ reserve }, { onSuccess: onDone })
  }
  return (
    <form onSubmit={submit} className="flex flex-wrap items-end gap-3">
      <div className="flex min-w-40 flex-1 flex-col gap-2">
        <Label htmlFor="step-reserve">Total guardado hoje (R$)</Label>
        <Input id="step-reserve" inputMode="decimal" required value={reserve} onChange={(e) => setReserve(e.target.value)} className="h-11 tabular-nums" />
      </div>
      <Button type="submit" className="h-11 px-5" disabled={save.isPending || !reserve.trim()}>
        Salvar
      </Button>
    </form>
  )
}
