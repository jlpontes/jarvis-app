import { useState, type FormEvent } from 'react'
import type { Bill, TransactionKind } from '@/api/client'
import { ConfirmButton } from '@/components/ConfirmButton'
import { FormSheet } from '@/components/FormSheet'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select } from '@/components/ui/select'
import { centsToInput } from '@/lib/money'
import { useCategories } from './useFinance'
import { usePlanning } from './usePlanning'

type Props = { target: Bill | 'new' | null; onClose: () => void }

export function BillSheet({ target, onClose }: Props) {
  const bill = target === 'new' ? null : target
  return (
    <FormSheet
      open={target !== null}
      onClose={onClose}
      title={bill ? 'Editar conta fixa' : 'Nova conta fixa'}
      description="O que se repete todo mês: aluguel, internet, salário."
    >
      <BillForm key={bill?.id ?? 'new'} bill={bill} onClose={onClose} />
    </FormSheet>
  )
}

function BillForm({ bill, onClose }: { bill: Bill | null; onClose: () => void }) {
  const [name, setName] = useState(bill?.name ?? '')
  const [kind, setKind] = useState<TransactionKind>(bill?.kind ?? 'expense')
  const [amount, setAmount] = useState(bill ? centsToInput(bill.amount_cents) : '')
  const [day, setDay] = useState(String(bill?.day ?? ''))
  const [category, setCategory] = useState(bill?.category ?? '')
  const categories = useCategories()
  const add = usePlanning('/api/planejamento/nova_conta')
  const edit = usePlanning('/api/planejamento/editar_conta')
  const close = usePlanning('/api/planejamento/encerrar_conta')
  const busy = add.isPending || edit.isPending || close.isPending

  const submit = (event: FormEvent) => {
    event.preventDefault()
    const values = { name, kind, amount, day: Number(day), category: category.trim() || 'outros' }
    if (bill) edit.mutate({ id: bill.id, ...values }, { onSuccess: onClose })
    else add.mutate(values, { onSuccess: onClose })
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-5">
      <div className="flex flex-col gap-2">
        <Label htmlFor="bill-name">Nome</Label>
        <Input id="bill-name" value={name} maxLength={80} required onChange={(e) => setName(e.target.value)} className="h-11" />
      </div>
      <div className="grid grid-cols-2 gap-3">
        <div className="flex min-w-0 flex-col gap-2">
          <Label htmlFor="bill-kind">Tipo</Label>
          <Select id="bill-kind" value={kind} onChange={(e) => setKind(e.target.value as TransactionKind)}>
            <option value="expense">Gasto</option>
            <option value="income">Receita</option>
          </Select>
        </div>
        <div className="flex min-w-0 flex-col gap-2">
          <Label htmlFor="bill-day">Dia do mês</Label>
          <Input id="bill-day" type="number" inputMode="numeric" min={1} max={31} required value={day} onChange={(e) => setDay(e.target.value)} className="h-11 tabular-nums" />
        </div>
      </div>
      <div className="flex flex-col gap-2">
        <Label htmlFor="bill-amount">Valor (R$)</Label>
        <Input id="bill-amount" inputMode="decimal" required value={amount} onChange={(e) => setAmount(e.target.value)} className="h-11 tabular-nums" />
      </div>
      <div className="flex flex-col gap-2">
        <Label htmlFor="bill-category">Categoria</Label>
        <Input id="bill-category" list="bill-categories" maxLength={40} value={category} placeholder="outros" onChange={(e) => setCategory(e.target.value)} className="h-11" />
        <datalist id="bill-categories">
          {(categories.data ?? []).map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </datalist>
      </div>
      <div className="flex flex-col-reverse gap-2 pt-2 sm:flex-row sm:justify-between">
        {bill && (
          <ConfirmButton
            label="Encerrar"
            title={`Encerrar “${bill.name}”?`}
            onConfirm={() => close.mutate({ bill: String(bill.id) }, { onSuccess: onClose })}
          >
            Ela deixa de aparecer. O que já foi pago continua nas finanças.
          </ConfirmButton>
        )}
        <Button type="submit" className="h-11 sm:ml-auto sm:h-10 sm:px-6" disabled={busy || !name.trim() || !amount.trim()}>
          Salvar
        </Button>
      </div>
    </form>
  )
}
