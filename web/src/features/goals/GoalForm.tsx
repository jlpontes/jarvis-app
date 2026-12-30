import { useState, type FormEvent } from 'react'
import type { Goal, GoalMeasure } from '@/api/client'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select } from '@/components/ui/select'
import { useInvestments } from '@/features/investments/useInvestments'
import { useRoutineConfig } from '@/features/routine/useRoutine'
import { todayISO } from '@/lib/dates'
import { targetToInput } from './text'
import { useGoalAction } from './useGoals'

const MEASURES: { value: GoalMeasure; label: string }[] = [
  { value: 'money', label: 'Juntar dinheiro' },
  { value: 'number', label: 'Um número meu (peso, livros)' },
  { value: 'habit', label: 'Somar um hábito' },
  { value: 'steps', label: 'Um projeto, passo a passo' },
]

const HABIT_TARGET = { minutes: 'Quantas horas', pages: 'Quantas páginas', check: 'Quantas vezes' }

export function GoalForm({ goal, onDone }: { goal: Goal | null; onDone: () => void }) {
  const [title, setTitle] = useState(goal?.title ?? '')
  const [measure, setMeasure] = useState<GoalMeasure>(goal?.measure ?? 'money')
  const [target, setTarget] = useState(goal ? targetToInput(goal) : '')
  const [unit, setUnit] = useState(goal?.unit ?? '')
  const [current, setCurrent] = useState('')
  const [habit, setHabit] = useState(goal?.habit ?? '')
  // "noted", "reserve", "invested" ou o número de um investimento.
  const [source, setSource] = useState(String(goal?.investment_id ?? goal?.follows ?? 'noted'))
  const [due, setDue] = useState(goal?.due ?? '')
  const [why, setWhy] = useState(goal?.why ?? '')
  const save = useGoalAction('/api/metas/salvar')
  const habits = useRoutineConfig().data?.habits ?? []
  const investments = useInvestments().data?.investments ?? []
  const names = habits.map((item) => item.name)
  if (goal?.habit && !names.includes(goal.habit)) names.push(goal.habit) // arquivado, mas ainda é o da meta
  const chosenUnit = habits.find((item) => item.name === habit)?.unit ?? goal?.habit_unit ?? 'check'
  const investment = /^\d+$/.test(source) ? Number(source) : null
  const notes = measure === 'number' || (measure === 'money' && source === 'noted')
  const ready = title.trim() && (measure === 'steps' || target.trim()) && (measure !== 'habit' || habit)

  const submit = (event: FormEvent) => {
    event.preventDefault()
    save.mutate(
      {
        id: goal?.id ?? null,
        title,
        measure,
        target: measure === 'steps' ? null : target,
        unit: measure === 'number' ? unit : null,
        current: !goal && notes && current.trim() ? current : null,
        habit: measure === 'habit' ? habit : null,
        follows: measure !== 'money' ? 'noted' : investment !== null ? 'invested' : (source as Goal['follows']),
        investment_id: measure === 'money' ? investment : null,
        due: due || null,
        why,
      },
      { onSuccess: onDone },
    )
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-5">
      <Field id="goal-title" label="Nome">
        <Input id="goal-title" value={title} maxLength={120} required placeholder="Viagem para a praia" onChange={(e) => setTitle(e.target.value)} className="h-11" />
      </Field>
      {!goal && (
        <Field id="goal-measure" label="Como medir">
          <Select id="goal-measure" value={measure} onChange={(e) => setMeasure(e.target.value as GoalMeasure)}>
            {MEASURES.map((item) => (
              <option key={item.value} value={item.value}>
                {item.label}
              </option>
            ))}
          </Select>
        </Field>
      )}
      {measure === 'money' && (
        <Field id="goal-source" label="De onde sai o valor">
          <Select id="goal-source" value={source} onChange={(e) => setSource(e.target.value)}>
            <option value="noted">Eu anoto quanto guardei</option>
            <option value="reserve">Da minha reserva</option>
            <option value="invested">De todos os investimentos</option>
            {investments.map((item) => (
              <option key={item.id} value={item.id}>
                Só de {item.name}
              </option>
            ))}
          </Select>
        </Field>
      )}
      {measure === 'habit' && (
        <Field id="goal-habit" label="Hábito">
          <Select id="goal-habit" value={habit} required onChange={(e) => setHabit(e.target.value)}>
            <option value="">Escolha</option>
            {names.map((name) => (
              <option key={name}>{name}</option>
            ))}
          </Select>
          {names.length === 0 && <p className="text-xs text-muted-foreground">Crie um hábito em Rotina antes.</p>}
        </Field>
      )}
      {measure === 'steps' && <p className="text-sm text-muted-foreground">Depois de criar, ponha os passos. Cada um vira uma tarefa na sua lista.</p>}
      {measure !== 'steps' && (
        <div className="grid grid-cols-2 items-end gap-3">
          <Field id="goal-target" label={measure === 'money' ? 'Quanto juntar (R$)' : measure === 'habit' ? HABIT_TARGET[chosenUnit] : 'Aonde chegar'}>
            <Input id="goal-target" inputMode="decimal" value={target} required onChange={(e) => setTarget(e.target.value)} className="h-11 tabular-nums" />
          </Field>
          {measure === 'number' && (
            <Field id="goal-unit" label="Unidade">
              <Input id="goal-unit" value={unit} maxLength={20} placeholder="kg, livros" onChange={(e) => setUnit(e.target.value)} className="h-11" />
            </Field>
          )}
          {!goal && notes && (
            <Field id="goal-current" label={measure === 'money' ? 'Já tenho (R$)' : 'Hoje está em'}>
              <Input id="goal-current" inputMode="decimal" value={current} onChange={(e) => setCurrent(e.target.value)} className="h-11 tabular-nums" />
            </Field>
          )}
        </div>
      )}
      <Field id="goal-due" label="Prazo (opcional)">
        <Input id="goal-due" type="date" value={due} min={goal?.due && goal.due < todayISO() ? goal.due : todayISO()} onChange={(e) => setDue(e.target.value)} className="h-11" />
      </Field>
      <Field id="goal-why" label="Por que isso importa (opcional)">
        <Input id="goal-why" value={why} maxLength={300} onChange={(e) => setWhy(e.target.value)} className="h-11" />
      </Field>
      {save.error && (
        <p role="alert" className="rounded-[var(--radius)] border border-destructive/30 p-4 text-sm">
          {save.error.message}
        </p>
      )}
      <Button type="submit" className="h-11 sm:ml-auto sm:h-10 sm:px-6" disabled={save.isPending || !ready}>
        Salvar
      </Button>
    </form>
  )
}

function Field({ id, label, children }: { id: string; label: string; children: React.ReactNode }) {
  return (
    <div className="flex min-w-0 flex-col gap-2">
      <Label htmlFor={id}>{label}</Label>
      {children}
    </div>
  )
}
