import { ChevronRight } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import type { Budget } from '@/api/client'
import { FormSheet } from '@/components/FormSheet'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { centsToInput } from '@/lib/money'
import { usePlanning } from './usePlanning'

type Props = { category: string | null; budget: Budget | undefined; onClose: () => void }

export function BudgetSheet({ category, budget, onClose }: Props) {
  return (
    <FormSheet
      open={category !== null}
      onClose={onClose}
      title={`Limite de ${category ?? ''}`}
      description="Quanto você quer gastar por mês, ou o que já gastou."
    >
      {category !== null && <BudgetForm key={category} category={category} budget={budget} onClose={onClose} />}
    </FormSheet>
  )
}

type FormProps = { category: string; budget: Budget | undefined; onClose: () => void }

function BudgetForm({ category, budget, onClose }: FormProps) {
  const [limit, setLimit] = useState(budget ? centsToInput(budget.limit_cents) : '')
  const save = usePlanning('/api/planejamento/definir_orcamento')
  const send = (value: string | null) => save.mutate({ category, limit: value }, { onSuccess: onClose })
  return (
    <form
      onSubmit={(event: FormEvent) => {
        event.preventDefault()
        send(limit)
      }}
      className="flex flex-col gap-5"
    >
      <div className="flex flex-col gap-2">
        <Label htmlFor="budget-limit">Limite por mês (R$)</Label>
        <Input id="budget-limit" inputMode="decimal" required value={limit} onChange={(e) => setLimit(e.target.value)} className="h-11 tabular-nums" />
      </div>
      <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-between">
        {budget && (
          <Button type="button" variant="outline" className="h-11 sm:h-10" disabled={save.isPending} onClick={() => send(null)}>
            Tirar o limite
          </Button>
        )}
        <Button type="submit" className="h-11 sm:ml-auto sm:h-10 sm:px-6" disabled={save.isPending || !limit.trim()}>
          Salvar
        </Button>
      </div>
      <Link to={`/gastos?texto=${encodeURIComponent(category)}`} className="flex min-h-11 items-center justify-between gap-3 border-t pt-3 text-sm font-medium text-primary">
        Ver os gastos de {category}, mês a mês
        <ChevronRight className="size-4 shrink-0" aria-hidden />
      </Link>
    </form>
  )
}
