import { X } from 'lucide-react'
import { useState, type FormEvent, type ReactNode } from 'react'
import type { Goal } from '@/api/client'
import { ConfirmButton } from '@/components/ConfirmButton'
import { FormSheet } from '@/components/FormSheet'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group'
import { SeriesChart } from '@/features/evolution/SeriesChart'
import { useTasks, useToggleTask } from '@/features/tasks/useTasks'
import { formatDue, formatFullDate, todayISO } from '@/lib/dates'
import { GoalBar } from './GoalBar'
import { GoalForm } from './GoalForm'
import { forecastText } from './text'
import { useGoalAction, useGoalHistory } from './useGoals'

export function GoalSheet({ goal, onClose }: { goal: Goal | null; onClose: () => void }) {
  return (
    <FormSheet open={goal !== null} onClose={onClose} title={goal?.title ?? ''} description={goal?.why || (goal ? `O progresso vem de: ${goal.source}.` : '')}>
      {goal && <Detail key={goal.id} goal={goal} onClose={onClose} />}
    </FormSheet>
  )
}

function Detail({ goal, onClose }: { goal: Goal; onClose: () => void }) {
  const change = useGoalAction('/api/metas/mudar')
  const remove = useGoalAction('/api/metas/remover')
  const ref = String(goal.id)
  const done = goal.done_on !== null
  const notes = goal.measure === 'number' || (goal.measure === 'money' && goal.follows === 'noted')
  const ahead = forecastText(goal)
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-col gap-3 panel p-4">
        <GoalBar goal={goal} />
        <div className="flex flex-col gap-0.5 text-xs text-muted-foreground tabular-nums">
          {goal.why && <p>O progresso vem de: {goal.source}.</p>}
          {goal.done_on && <p>Concluída em {formatFullDate(goal.done_on)}</p>}
          {!done && goal.due && <p>Prazo: {formatFullDate(goal.due)}</p>}
          {goal.needed_text && <p>{goal.needed_text} por mês para chegar no prazo</p>}
        </div>
        {ahead && <p className="forecast px-3 py-2 text-xs text-muted-foreground">{ahead}. Se o ritmo mudar, a data muda junto.</p>}
      </div>
      {!done && notes && <NoteForm goal={goal} />}
      {(goal.steps.length > 0 || !done) && <Steps goal={goal} />}
      <History goal={goal} />
      {goal.entries.length > 0 && (
        <Section title="O que você anotou">
          <Entries goal={goal} />
        </Section>
      )}
      <Section title="Corrigir os dados">
        <GoalForm key={`${goal.title}-${goal.target}-${goal.due}`} goal={goal} onDone={onClose} />
      </Section>
      <div className="flex flex-col-reverse gap-2 pt-2 sm:flex-row sm:justify-between">
        <ConfirmButton label="Apagar" title={`Apagar “${goal.title}”?`} onConfirm={() => remove.mutate({ goal: ref }, { onSuccess: onClose })}>
          {goal.steps.length > 0 ? 'A meta some com o histórico dela. As tarefas continuam na sua lista.' : 'A meta some com o histórico dela.'}
        </ConfirmButton>
        <Button
          variant={goal.reached && !done ? 'default' : 'outline'}
          className="h-11 sm:h-10"
          disabled={change.isPending}
          onClick={() => change.mutate({ goal: ref, done: !done }, { onSuccess: onClose })}
        >
          {done ? 'Reabrir' : 'Dar por concluída'}
        </Button>
      </div>
    </div>
  )
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <details className="panel">
      <summary className="flex min-h-11 cursor-pointer items-center px-4 text-sm font-medium">{title}</summary>
      <div className="border-t p-4">{children}</div>
    </details>
  )
}

/** Somar é o gesto comum em dinheiro e livros; dizer o total, no peso. */
function NoteForm({ goal }: { goal: Goal }) {
  const [mode, setMode] = useState<'added' | 'total'>(goal.measure === 'money' ? 'added' : 'total')
  const [value, setValue] = useState('')
  const [date, setDate] = useState(todayISO())
  const save = useGoalAction('/api/metas/anotar')
  const submit = (event: FormEvent) => {
    event.preventDefault()
    save.mutate({ goal: String(goal.id), date, [mode]: value }, { onSuccess: () => setValue('') })
  }
  const suffix = goal.measure === 'money' ? ' (R$)' : goal.unit ? ` (${goal.unit})` : ''
  return (
    <form onSubmit={submit} className="flex flex-col gap-3 panel p-4">
      <ToggleGroup type="single" variant="outline" value={mode} onValueChange={(next) => next && setMode(next as 'added' | 'total')} aria-label="O que você vai anotar" className="w-full">
        <ToggleGroupItem value="added" className="h-11 flex-1">
          Somou mais
        </ToggleGroupItem>
        <ToggleGroupItem value="total" className="h-11 flex-1">
          Está em
        </ToggleGroupItem>
      </ToggleGroup>
      <div className="grid grid-cols-2 gap-3">
        <div className="flex min-w-0 flex-col gap-2">
          <Label htmlFor="goal-value">{(mode === 'added' ? 'Quanto somou' : 'Total de hoje') + suffix}</Label>
          <Input id="goal-value" inputMode="decimal" value={value} required onChange={(e) => setValue(e.target.value)} className="h-11 tabular-nums" />
        </div>
        <div className="flex min-w-0 flex-col gap-2">
          <Label htmlFor="goal-date">Dia</Label>
          <Input id="goal-date" type="date" value={date} max={todayISO()} required onChange={(e) => setDate(e.target.value)} className="h-11" />
        </div>
      </div>
      <Button type="submit" className="h-11" disabled={save.isPending || !value.trim()}>
        Anotar
      </Button>
    </form>
  )
}

/** Só com dois pontos ou mais: antes disso não há linha. */
function History({ goal }: { goal: Goal }) {
  const { data } = useGoalHistory(goal.id)
  if (!data || data.points.length < 2) return null
  return (
    <Section title="No tempo">
      <SeriesChart series={data} bare />
    </Section>
  )
}

/** Os passos são tarefas de verdade: marcar aqui marca lá. */
function Steps({ goal }: { goal: Goal }) {
  const [title, setTitle] = useState('')
  const add = useGoalAction('/api/metas/passo')
  const tasks = useTasks().data ?? []
  const toggle = useToggleTask()
  const submit = (event: FormEvent) => {
    event.preventDefault()
    add.mutate({ goal: String(goal.id), title }, { onSuccess: () => setTitle('') })
  }
  return (
    <div className="flex flex-col panel">
      <h3 className="px-4 pt-3 text-sm font-medium">Passos</h3>
      {goal.steps.length > 0 && (
        <ul aria-label="Passos">
          {goal.steps.map((step) => {
            const task = tasks.find((item) => item.id === step.task_id)
            const checked = task?.done ?? step.done
            return (
              <li key={step.task_id} className="flex min-h-12 items-center pr-4">
                <span className="grid size-12 shrink-0 place-items-center">
                  <Checkbox
                    checked={checked}
                    disabled={!task}
                    onCheckedChange={() => task && toggle(task)}
                    className="size-5 rounded-full after:-inset-3.5"
                    aria-label={checked ? `Reabrir “${step.title}”` : `Concluir “${step.title}”`}
                  />
                </span>
                <span className={checked ? 'min-w-0 flex-1 text-sm break-words text-muted-foreground line-through' : 'min-w-0 flex-1 text-sm break-words'}>{step.title}</span>
                {step.due_date && !checked && <span className="shrink-0 pl-2 text-xs text-muted-foreground tabular-nums">{formatDue(step.due_date, todayISO())}</span>}
              </li>
            )
          })}
        </ul>
      )}
      {goal.done_on === null && (
        <form onSubmit={submit} className="flex gap-2 p-4 pt-3">
          <Input aria-label="Novo passo" placeholder="Novo passo" value={title} maxLength={500} onChange={(e) => setTitle(e.target.value)} className="h-11" />
          <Button type="submit" variant="outline" className="h-11" disabled={add.isPending || !title.trim()}>
            Pôr
          </Button>
        </form>
      )}
    </div>
  )
}

function Entries({ goal }: { goal: Goal }) {
  const remove = useGoalAction('/api/metas/desanotar')
  return (
    <ul className="-my-2 divide-y">
      {goal.entries.map((entry) => (
        <li key={entry.id} className="flex min-h-11 items-center gap-3 text-sm">
          <span className="min-w-0 flex-1 tabular-nums">{entry.added ? `+ ${entry.text}` : `Total: ${entry.text}`}</span>
          <span className="text-xs text-muted-foreground tabular-nums">{formatDue(entry.date, todayISO())}</span>
          <Button variant="ghost" size="icon" className="-mr-2 size-11" aria-label={`Apagar ${entry.text}`} disabled={remove.isPending} onClick={() => remove.mutate({ id: entry.id })}>
            <X aria-hidden />
          </Button>
        </li>
      ))}
    </ul>
  )
}
