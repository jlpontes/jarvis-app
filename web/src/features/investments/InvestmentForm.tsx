import { useState, type FormEvent } from 'react'
import type { Investment } from '@/api/client'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select } from '@/components/ui/select'
import { KIND_LABEL, rateToInput } from './terms'
import { useInvest } from './useInvestments'

/** Cadastro e correção. O saldo só se pede no cadastro; depois ele se atualiza à parte. */
export function InvestmentForm({ item, onDone }: { item?: Investment; onDone: () => void }) {
  const [name, setName] = useState(item?.name ?? '')
  const [kind, setKind] = useState<Investment['kind']>(item?.kind ?? 'cdi')
  const [rate, setRate] = useState(item ? rateToInput(item.rate) : '100')
  const [taxed, setTaxed] = useState(item?.taxed ?? true)
  const [note, setNote] = useState(item?.note ?? '')
  const [balance, setBalance] = useState('')
  const [invested, setInvested] = useState('')
  const add = useInvest('/api/investimentos/novo')
  const edit = useInvest('/api/investimentos/editar')
  const rents = kind === 'cdi' || kind === 'fixed'

  const submit = (event: FormEvent) => {
    event.preventDefault()
    const terms = { name, kind, rate: rate.trim() || null, taxed, note }
    if (item) edit.mutate({ id: item.id, ...terms }, { onSuccess: onDone })
    else add.mutate({ ...terms, balance, invested: invested.trim() || null }, { onSuccess: onDone })
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-5">
      <div className="flex flex-col gap-2">
        <Label htmlFor="inv-name">Nome</Label>
        <Input id="inv-name" value={name} maxLength={80} required placeholder="Caixinha, CDB do banco…" onChange={(e) => setName(e.target.value)} className="h-11" />
      </div>
      <div className="flex flex-col gap-2">
        <Label htmlFor="inv-kind">Tipo</Label>
        <Select
          id="inv-kind"
          value={kind}
          onChange={(e) => {
            const next = e.target.value as Investment['kind']
            setKind(next)
            if (!item) setRate(next === 'cdi' ? '100' : '')
          }}
        >
          {Object.entries(KIND_LABEL).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </Select>
      </div>
      <div className="flex flex-col gap-2">
        <Label htmlFor="inv-rate">{kind === 'fixed' ? 'Taxa por ano (%)' : `Quanto do CDI (%)${rents ? '' : ', se souber'}`}</Label>
        <Input id="inv-rate" inputMode="decimal" value={rate} required={rents} placeholder={kind === 'fixed' ? '12,5' : '100'} onChange={(e) => setRate(e.target.value)} className="h-11 tabular-nums" />
        {!rents && <p className="text-xs text-muted-foreground">Vazio: o Jarvis mede a média pelos saldos que você informar.</p>}
      </div>
      {rents && (
        <Label className="flex min-h-11 items-center gap-3 font-normal">
          <Checkbox checked={taxed} onCheckedChange={(value) => setTaxed(value === true)} className="size-5" />
          Paga imposto de renda (LCI e LCA não pagam)
        </Label>
      )}
      {!item && (
        <div className="grid grid-cols-2 gap-3">
          <div className="flex min-w-0 flex-col gap-2">
            <Label htmlFor="inv-balance">Saldo de hoje (R$)</Label>
            <Input id="inv-balance" inputMode="decimal" value={balance} required placeholder="0,00" onChange={(e) => setBalance(e.target.value)} className="h-11 tabular-nums" />
          </div>
          <div className="flex min-w-0 flex-col gap-2">
            <Label htmlFor="inv-invested">Já aplicado (opcional)</Label>
            <Input id="inv-invested" inputMode="decimal" value={invested} placeholder="0,00" onChange={(e) => setInvested(e.target.value)} className="h-11 tabular-nums" />
          </div>
        </div>
      )}
      <div className="flex flex-col gap-2">
        <Label htmlFor="inv-note">Observação (opcional)</Label>
        <Input id="inv-note" value={note} maxLength={300} placeholder="Vence em…, só posso sacar depois de…" onChange={(e) => setNote(e.target.value)} className="h-11" />
      </div>
      <Button type="submit" className="h-11" disabled={add.isPending || edit.isPending || !name.trim() || (!item && !balance.trim())}>
        Salvar
      </Button>
    </form>
  )
}
