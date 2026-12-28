import { useState, type FormEvent } from 'react'
import type { PayrollTerms } from '@/api/client'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select } from '@/components/ui/select'
import { centsToInput } from '@/lib/money'
import { useSaveTerms } from './usePayroll'

const WEEKS = [44, 40, 36, 30, 20]
const rateToInput = (rate: number) => String(rate / 100).replace('.', ',')

type Props = { terms: PayrollTerms | null; month: string; onDone: () => void }

/** O que está no contrato e no holerite. Mudar vale do mês escolhido em diante. */
export function TermsForm({ terms, month, onDone }: Props) {
  const [gross, setGross] = useState(terms ? centsToInput(terms.gross_cents) : '')
  const [weekly, setWeekly] = useState(terms ? String(terms.weekly_hours) : '')
  const [taxed, setTaxed] = useState(terms?.taxed ?? true)
  const [dependents, setDependents] = useState(String(terms?.dependents ?? 0))
  const [byRate, setByRate] = useState(!terms?.pension_cents)
  const [pension, setPension] = useState(terms?.pension_rate ? rateToInput(terms.pension_rate) : terms?.pension_cents ? centsToInput(terms.pension_cents) : '')
  const [other, setOther] = useState(terms?.other_cents ? centsToInput(terms.other_cents) : '')
  const [paysExtra, setPaysExtra] = useState(terms?.pays_extra ?? true)
  const [extraRate, setExtraRate] = useState(String(terms?.extra_rate ?? 50))
  const [from, setFrom] = useState(month)
  const save = useSaveTerms()
  const weeks = terms && !WEEKS.includes(terms.weekly_hours) ? [terms.weekly_hours, ...WEEKS] : WEEKS

  const submit = (event: FormEvent) => {
    event.preventDefault()
    const rate = byRate && pension.trim() !== '' && !/^[0.,]+$/.test(pension.trim())
    save.mutate(
      {
        gross,
        weekly_hours: Number(weekly),
        taxed,
        dependents: Number(dependents) || 0,
        // Vazio ou zero: sem previdência.
        ...(rate ? { pension_percent: pension } : { pension: byRate ? '0' : pension.trim() || '0' }),
        other: other.trim() || '0',
        pays_extra: paysExtra,
        extra_rate: Number(extraRate) || 0,
        from_month: from,
      },
      { onSuccess: onDone },
    )
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-5">
      <div className="grid grid-cols-2 gap-3">
        <Field id="pay-gross" label="Salário bruto (R$)" value={gross} onChange={setGross} required />
        <div className="flex min-w-0 flex-col gap-2">
          <Label htmlFor="pay-weekly">Horas por semana</Label>
          <Select id="pay-weekly" required value={weekly} onChange={(e) => setWeekly(e.target.value)}>
            <option value="" disabled>
              Escolha
            </option>
            {weeks.map((hours) => (
              <option key={hours} value={hours}>
                {hours} h
              </option>
            ))}
          </Select>
        </div>
      </div>
      <Check checked={taxed} onChange={setTaxed} label="Desconta INSS e imposto de renda" hint="É o caso de quem tem carteira assinada." />
      <div className="grid grid-cols-2 gap-3">
        <div className="flex min-w-0 flex-col gap-2">
          <Label htmlFor="pay-pension-kind">Previdência privada</Label>
          <Select id="pay-pension-kind" value={byRate ? 'rate' : 'cents'} onChange={(e) => setByRate(e.target.value === 'rate')}>
            <option value="rate">% do bruto</option>
            <option value="cents">Valor fixo</option>
          </Select>
        </div>
        <Field id="pay-pension" label={byRate ? 'Quantos %' : 'Quanto (R$)'} value={pension} onChange={setPension} placeholder="nenhuma" />
        <Field id="pay-other" label="Outros descontos (R$)" value={other} onChange={setOther} placeholder="nenhum" />
        <Field id="pay-dependents" label="Dependentes" value={dependents} onChange={setDependents} />
      </div>
      <p className="-mt-2 text-xs text-muted-foreground">Em outros descontos entram plano de saúde, vale ou a parcela de um empréstimo no salário.</p>
      <Check checked={paysExtra} onChange={setPaysExtra} label="A empresa paga hora extra" hint="Desmarque se é banco de horas: o saldo aparece, e o salário não muda." />
      <div className="grid grid-cols-2 gap-3">
        {paysExtra && <Field id="pay-extra" label="Adicional da extra (%)" value={extraRate} onChange={setExtraRate} />}
        <div className="flex min-w-0 flex-col gap-2">
          <Label htmlFor="pay-from">Vale a partir de</Label>
          <Input id="pay-from" type="month" required value={from} onChange={(e) => setFrom(e.target.value)} className="h-11 tabular-nums" />
        </div>
      </div>
      <Button type="submit" className="h-11" disabled={save.isPending || !gross.trim() || !weekly || !from}>
        Salvar
      </Button>
    </form>
  )
}

type FieldProps = { id: string; label: string; value: string; onChange: (value: string) => void; placeholder?: string; required?: boolean }

export function Field({ id, label, value, onChange, placeholder, required }: FieldProps) {
  return (
    <div className="flex min-w-0 flex-col justify-end gap-2">
      <Label htmlFor={id}>{label}</Label>
      <Input
        id={id}
        inputMode="decimal"
        autoComplete="off"
        value={value}
        placeholder={placeholder}
        required={required}
        onChange={(e) => onChange(e.target.value)}
        className="h-11 tabular-nums"
      />
    </div>
  )
}

function Check({ checked, onChange, label, hint }: { checked: boolean; onChange: (value: boolean) => void; label: string; hint: string }) {
  return (
    <Label className="flex min-h-11 items-center gap-3 font-normal">
      <Checkbox checked={checked} onCheckedChange={(value) => onChange(value === true)} className="size-5" />
      <span>
        {label}
        <span className="mt-1 block text-xs text-muted-foreground">{hint}</span>
      </span>
    </Label>
  )
}
