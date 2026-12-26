import { useState, type FormEvent } from 'react'
import type { Bill, TransactionKind } from '@/api/client'
import { ConfirmButton } from '@/components/ConfirmButton'
import { FormSheet } from '@/components/FormSheet'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select } from '@/components/ui/select'
import { centsToInput, formatCents } from '@/lib/money'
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
  const [onCard, setOnCard] = useState(bill?.on_card ?? false)
  const categories = useCategories()
  const add = usePlanning('/api/planejamento/nova_conta')
  const edit = usePlanning('/api/planejamento/editar_conta')
  const close = usePlanning('/api/planejamento/encerrar_conta')
  const reopen = usePlanning('/api/planejamento/desfazer_pagamento')
  const busy = add.isPending || edit.isPending || close.isPending || reopen.isPending

  const submit = (event: FormEvent) => {
    event.preventDefault()
    const values = { name, kind, amount, day: Number(day), on_card: onCard && kind === 'expense', category: category.trim() || null }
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
        <Input id="bill-category" list="bill-categories" maxLength={40} value={category} placeholder="automática" onChange={(e) => setCategory(e.target.value)} className="h-11" />
        <datalist id="bill-categories">
          {(categories.data ?? []).map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </datalist>
      </div>
      {kind === 'expense' && (
        <Label className="flex min-h-11 items-center gap-3 font-normal">
          <Checkbox checked={onCard} onCheckedChange={(value) => setOnCard(value === true)} className="size-5" />
          <span>
            Cobrada no cartão
            <span className="mt-1 block text-xs text-muted-foreground">Não pede “Paguei”: o Jarvis reconhece quando ela chega na fatura.</span>
          </span>
        </Label>
      )}
      {bill && bill.paid_cents !== null && (
        <div className="flex items-center justify-between gap-3 rounded-[var(--radius)] border p-3 text-sm">
          <span className="tabular-nums">
            {bill.kind === 'income' ? 'Recebida' : 'Paga'} neste mês: {formatCents(bill.paid_cents)}
          </span>
          <Button
            type="button"
            variant="ghost"
            className="h-11"
            disabled={busy}
            onClick={() => reopen.mutate({ bill: String(bill.id), month: bill.month }, { onSuccess: onClose })}
          >
            Reabrir
          </Button>
        </div>
      )}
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
