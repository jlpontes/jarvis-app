import { useDeferredValue, useId, useState, type FormEvent } from 'react'
import type { PayrollTerms } from '@/api/client'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select } from '@/components/ui/select'
import { formatCents } from '@/lib/money'
import { argsOf, draftOf, isReady, type TermsDraft } from './terms'
import { usePreview, useSaveTerms } from './usePayroll'

const WEEKS = [44, 40, 36, 30, 20]

type Props = { terms: PayrollTerms | null; month: string; onDone: () => void }

/** O que está no contrato e no holerite. Mudar vale do mês escolhido em diante. */
export function TermsForm({ terms, month, onDone }: Props) {
  const [draft, setDraft] = useState(() => draftOf(terms))
  const [from, setFrom] = useState(month)
  const save = useSaveTerms()

  const submit = (event: FormEvent) => {
    event.preventDefault()
    save.mutate({ ...argsOf(draft), from_month: from }, { onSuccess: onDone })
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-5">
      <TermsFields draft={draft} onChange={setDraft} />
      <div className="flex min-w-0 flex-col gap-2">
        <Label htmlFor="pay-from">Vale a partir de</Label>
        <Input id="pay-from" type="month" required value={from} onChange={(e) => setFrom(e.target.value)} className="h-11 tabular-nums" />
      </div>
      <Button type="submit" className="h-11" disabled={save.isPending || !isReady(draft) || !from}>
        Salvar
      </Button>
    </form>
  )
}

type FieldsProps = { draft: TermsDraft; onChange: (draft: TermsDraft) => void }

/** Os campos do salário, para quem já tem um formulário em volta. */
export function TermsFields({ draft, onChange }: FieldsProps) {
  const id = useId() // a folha do holerite abre por cima do mesmo formulário
  const set = <K extends keyof TermsDraft>(key: K) => (value: TermsDraft[K]) => onChange({ ...draft, [key]: value })
  const known = Number(draft.weekly)
  const weeks = known && !WEEKS.includes(known) ? [known, ...WEEKS] : WEEKS
  return (
    <>
      <div className="grid grid-cols-2 gap-3">
        <Field id={`${id}-gross`} label="Salário bruto (R$)" value={draft.gross} onChange={set('gross')} required />
        <div className="flex min-w-0 flex-col gap-2">
          <Label htmlFor={`${id}-weekly`}>Horas por semana</Label>
          <Select id={`${id}-weekly`} required value={draft.weekly} onChange={(e) => set('weekly')(e.target.value)}>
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
      <Check checked={draft.taxed} onChange={set('taxed')} label="Desconta INSS e imposto de renda" hint="É o caso de quem tem carteira assinada." />
      <div className="grid grid-cols-2 gap-3">
        <div className="flex min-w-0 flex-col gap-2">
          <Label htmlFor={`${id}-pension-kind`}>Previdência privada</Label>
          <Select id={`${id}-pension-kind`} value={draft.byRate ? 'rate' : 'cents'} onChange={(e) => set('byRate')(e.target.value === 'rate')}>
            <option value="rate">% do bruto</option>
            <option value="cents">Valor fixo</option>
          </Select>
        </div>
        <Field id={`${id}-pension`} label={draft.byRate ? 'Quantos %' : 'Quanto (R$)'} value={draft.pension} onChange={set('pension')} placeholder="nenhuma" />
        <Field id={`${id}-other`} label="Outros descontos (R$)" value={draft.other} onChange={set('other')} placeholder="nenhum" />
        <Field id={`${id}-dependents`} label="Dependentes" value={draft.dependents} onChange={set('dependents')} />
      </div>
      <p className="-mt-2 text-xs text-muted-foreground">Em outros descontos entram plano de saúde, vale ou a parcela de um empréstimo no salário.</p>
      <Check
        checked={draft.paysExtra}
        onChange={set('paysExtra')}
        label="A empresa paga hora extra"
        hint="Desmarque se é banco de horas: o saldo aparece, e o salário não muda."
      />
      {draft.paysExtra && <Field id={`${id}-extra`} label="Adicional da extra (%)" value={draft.extraRate} onChange={set('extraRate')} />}
    </>
  )
}

/** Quanto deve cair na conta, calculado enquanto a pessoa digita. Nada é guardado. */
export function NetPreview({ draft }: { draft: TermsDraft }) {
  const preview = usePreview(useDeferredValue(draft))
  if (!isReady(draft)) return <p className="text-sm text-muted-foreground">Com o bruto e as horas, o Jarvis calcula quanto cai na conta.</p>
  const check = preview.data
  return (
    <div aria-live="polite" className="rounded-[var(--radius)] border bg-card p-4 text-sm">
      {preview.isError && <p className="text-muted-foreground">{preview.error.message}</p>}
      {check && !preview.isError && (
        <>
          <p className="text-xs text-muted-foreground">Deve cair na conta, num mês sem extras</p>
          <p className="text-xl font-semibold tracking-tight tabular-nums">{formatCents(check.net_cents)}</p>
          <ul className="mt-2 flex flex-col gap-1 text-xs text-muted-foreground tabular-nums">
            {check.lines
              .filter((line) => line.amount_cents < 0)
              .map((line) => (
                <li key={line.kind} className="flex justify-between gap-3">
                  <span>{line.name}</span>
                  <span>{formatCents(line.amount_cents)}</span>
                </li>
              ))}
          </ul>
        </>
      )}
    </div>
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

export function Check({ checked, onChange, label, hint }: { checked: boolean; onChange: (value: boolean) => void; label: string; hint: string }) {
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
