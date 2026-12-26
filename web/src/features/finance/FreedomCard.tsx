import { useState, type FormEvent } from 'react'
import type { Freedom } from '@/api/client'
import { FormSheet } from '@/components/FormSheet'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { formatFullDate } from '@/lib/dates'
import { centsToInput, formatCents } from '@/lib/money'
import { usePlanning } from './usePlanning'

const decimal = new Intl.NumberFormat('pt-BR', { maximumFractionDigits: 1 })
const inMonths = (n: number) => `${decimal.format(n)} ${n === 1 ? 'mês' : 'meses'}`

/** A meta de liberdade: por quanto tempo o que está guardado paga a vida. */
export function FreedomCard({ freedom }: { freedom: Freedom }) {
  const [open, setOpen] = useState(false)
  const { months, goal_months: goal } = freedom
  const share = months !== null && goal ? Math.min(months / goal, 1) : 0

  return (
    <section aria-label="Liberdade" className="rounded-2xl border bg-linear-to-br from-accent to-card p-5">
      <div className="flex items-start justify-between gap-3">
        <p className="text-xs font-semibold tracking-wider text-accent-foreground uppercase">Liberdade</p>
        <button
          type="button"
          onClick={() => setOpen(true)}
          className="-my-2 rounded-md py-2 text-sm font-medium text-primary underline-offset-4 hover:underline"
        >
          {freedom.reserve_cents === null ? 'Começar' : 'Atualizar'}
        </button>
      </div>
      {months === null ? (
        <p className="mt-2 text-sm text-balance text-muted-foreground">
          {freedom.reserve_cents === null
            ? 'Quantos meses você viveria com o que já guardou? Diga quanto tem e o Jarvis faz a conta.'
            : 'Falta o custo de um mês. Informe um valor, ou espere fechar o primeiro mês com gastos.'}
        </p>
      ) : (
        <>
          <p className="mt-1 text-2xl font-semibold tracking-tight tabular-nums">{inMonths(months)}</p>
          <p className="text-sm text-muted-foreground">de vida já guardados{goal ? `, de ${goal}` : ''}</p>
          {goal && (
            <div aria-hidden className="mt-4 h-2 overflow-hidden rounded-full bg-foreground/10">
              <div className="h-full rounded-full bg-primary" style={{ width: `${share * 100}%` }} />
            </div>
          )}
          <Basis freedom={freedom} />
        </>
      )}
      <FormSheet
        open={open}
        onClose={() => setOpen(false)}
        title="Meta de liberdade"
        description="O Jarvis só usa o que você informa e os gastos lançados."
      >
        <FreedomForm freedom={freedom} onClose={() => setOpen(false)} />
      </FormSheet>
    </section>
  )
}

/** De onde vêm os números, e a projeção sempre com esse nome. */
function Basis({ freedom }: { freedom: Freedom }) {
  const cost = freedom.cost_informed
    ? 'informado por você'
    : `média de ${freedom.cost_months} ${freedom.cost_months === 1 ? 'mês fechado' : 'meses fechados'}`
  return (
    <div className="mt-3 flex flex-col gap-1 text-xs text-muted-foreground tabular-nums">
      {freedom.reserve_cents !== null && freedom.reserve_date && (
        <p>
          {formatCents(freedom.reserve_cents)} guardados em {formatFullDate(freedom.reserve_date)}
        </p>
      )}
      {freedom.cost_cents !== null && (
        <p>
          {formatCents(freedom.cost_cents)} por mês, {cost}
        </p>
      )}
      {freedom.months_to_goal !== null && freedom.months_to_goal > 0 && (
        <p>Projeção: a meta chega em cerca de {inMonths(freedom.months_to_goal)}, no ritmo atual</p>
      )}
    </div>
  )
}

function FreedomForm({ freedom, onClose }: { freedom: Freedom; onClose: () => void }) {
  const [reserve, setReserve] = useState(freedom.reserve_cents === null ? '' : centsToInput(freedom.reserve_cents))
  const [goal, setGoal] = useState(String(freedom.goal_months ?? ''))
  const [cost, setCost] = useState(freedom.cost_informed && freedom.cost_cents ? centsToInput(freedom.cost_cents) : '')
  const save = usePlanning('/api/planejamento/atualizar_liberdade')

  const submit = (event: FormEvent) => {
    event.preventDefault()
    save.mutate(
      {
        reserve,
        goal_months: goal ? Number(goal) : null,
        monthly_cost: cost.trim() || null,
      },
      { onSuccess: onClose },
    )
  }
  return (
    <form onSubmit={submit} className="flex flex-col gap-5">
      <div className="flex flex-col gap-2">
        <Label htmlFor="free-reserve">Quanto tenho guardado (R$)</Label>
        <Input id="free-reserve" inputMode="decimal" value={reserve} onChange={(e) => setReserve(e.target.value)} placeholder="0,00" required className="h-11 tabular-nums" />
      </div>
      <div className="flex flex-col gap-2">
        <Label htmlFor="free-goal">Meta, em meses de vida</Label>
        <Input id="free-goal" type="number" inputMode="numeric" min={1} max={600} value={goal} onChange={(e) => setGoal(e.target.value)} className="h-11 tabular-nums" />
      </div>
      <div className="flex flex-col gap-2">
        <Label htmlFor="free-cost">Custo de um mês (R$)</Label>
        <Input id="free-cost" inputMode="decimal" value={cost} onChange={(e) => setCost(e.target.value)} className="h-11 tabular-nums" />
        <p className="text-xs text-muted-foreground">Vazio usa a média dos seus últimos meses fechados.</p>
      </div>
      <Button type="submit" className="h-11" disabled={save.isPending || !reserve.trim()}>
        Salvar
      </Button>
    </form>
  )
}
