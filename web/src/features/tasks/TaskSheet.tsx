import { useState, type FormEvent } from 'react'
import { Trash2 } from 'lucide-react'
import type { Priority, Task } from '@/api/client'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select } from '@/components/ui/select'
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from '@/components/ui/sheet'
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group'
import { addDays, repeatChoices, todayISO } from '@/lib/dates'
import { cn } from '@/lib/utils'
import { useMediaQuery } from '@/lib/useMediaQuery'

const PRIORITIES: { value: Priority; label: string }[] = [
  { value: 'low', label: 'Baixa' },
  { value: 'medium', label: 'Média' },
  { value: 'high', label: 'Alta' },
]

export type TaskChanges = { title?: string; due_date?: string | null; due_time?: string | null; priority?: Priority; repeat?: string | null }

type Props = {
  task: Task | null
  onClose: () => void
  onSave: (task: Task, changes: TaskChanges) => void
  onRemove: (task: Task) => void
}

/** Editar uma tarefa: de baixo no celular, da direita no desktop. */
export function TaskSheet({ task, onClose, onSave, onRemove }: Props) {
  const desktop = useMediaQuery('(min-width: 768px)')
  return (
    <Sheet open={task !== null} onOpenChange={(open) => !open && onClose()}>
      <SheetContent
        side={desktop ? 'right' : 'bottom'}
        // No celular, focar o título abriria o teclado por cima do sheet.
        onOpenAutoFocus={desktop ? undefined : (event) => event.preventDefault()}
        className={cn(desktop ? 'w-full sm:max-w-md' : 'max-h-[90dvh] rounded-t-2xl pb-[env(safe-area-inset-bottom)]')}
      >
        <SheetHeader className="px-5 pt-5">
          <SheetTitle className="text-base font-semibold">Editar tarefa</SheetTitle>
          <SheetDescription className="sr-only">Título, prazo, hora, repetição e prioridade.</SheetDescription>
        </SheetHeader>
        {task && <TaskForm key={task.id} task={task} onSave={onSave} onRemove={onRemove} />}
      </SheetContent>
    </Sheet>
  )
}

function TaskForm({ task, onSave, onRemove }: Omit<Props, 'onClose'> & { task: Task }) {
  const [title, setTitle] = useState(task.title)
  const [due, setDue] = useState(task.due_date ?? '')
  const [time, setTime] = useState(task.due_time ?? '')
  const [priority, setPriority] = useState<Priority>(task.priority)
  const [repeat, setRepeat] = useState(task.repeat ?? '')
  const today = todayISO()

  /** `day`: o prazo de um atalho, que já salva. */
  const save = (day = due) => {
    const changes: TaskChanges = {}
    if (title.trim() !== task.title) changes.title = title.trim()
    if ((day || null) !== task.due_date) changes.due_date = day || null
    // Sem dia não há hora: apagar o prazo apaga as duas.
    const dueTime = day && time ? time : null
    if (dueTime !== task.due_time) changes.due_time = dueTime
    if (priority !== task.priority) changes.priority = priority
    if (day && (repeat || null) !== task.repeat) changes.repeat = repeat || null
    onSave(task, changes)
  }

  const submit = (event: FormEvent) => {
    event.preventDefault()
    save()
  }

  const shortcuts = [
    { label: 'Hoje', value: today },
    { label: 'Amanhã', value: addDays(today, 1) },
    { label: 'Sem prazo', value: '' },
  ]

  return (
    <form onSubmit={submit} className="flex flex-col gap-6 overflow-y-auto px-5 pb-5">
      <div className="flex flex-col gap-2">
        <Label htmlFor="task-title">Título</Label>
        <Input
          id="task-title"
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          maxLength={500}
          className="h-11"
          required
        />
      </div>

      <div className="flex flex-col gap-2">
        <div className="grid grid-cols-[1fr_8rem] gap-3">
          <div className="flex min-w-0 flex-col gap-2">
            <Label htmlFor="task-due">Prazo</Label>
            <Input
              id="task-due"
              type="date"
              value={due}
              onChange={(e) => setDue(e.target.value)}
              className="h-11 tabular-nums"
            />
          </div>
          <div className="flex min-w-0 flex-col gap-2">
            <Label htmlFor="task-time">Hora do aviso</Label>
            <Input
              id="task-time"
              type="time"
              value={due ? time : ''}
              disabled={!due}
              onChange={(e) => setTime(e.target.value)}
              className="h-11 tabular-nums"
            />
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          {shortcuts.map((s) => (
            <Button
              key={s.label}
              type="button"
              variant="outline"
              disabled={!title.trim()}
              aria-pressed={due === s.value}
              className="h-11 aria-pressed:border-primary aria-pressed:bg-accent aria-pressed:text-accent-foreground"
              onClick={() => save(s.value)}
            >
              {s.label}
            </Button>
          ))}
        </div>
      </div>

      <div className="flex flex-col gap-2">
        <Label htmlFor="task-repeat">Repetir</Label>
        <Select id="task-repeat" value={due ? repeat : ''} disabled={!due} onChange={(e) => setRepeat(e.target.value)}>
          <option value="">Não repete</option>
          {repeatChoices(due || today, task.repeat).map((choice) => (
            <option key={choice} value={choice}>
              {choice[0].toUpperCase() + choice.slice(1)}
            </option>
          ))}
        </Select>
        {due && repeat && <p className="text-xs text-muted-foreground">Ao concluir, a próxima aparece sozinha.</p>}
      </div>

      <fieldset className="flex flex-col gap-2">
        <legend className="mb-2 text-sm font-medium">Prioridade</legend>
        <ToggleGroup
          type="single"
          variant="outline"
          spacing={0}
          value={priority}
          onValueChange={(value) => value && setPriority(value as Priority)}
          className="w-full"
        >
          {PRIORITIES.map((p) => (
            <ToggleGroupItem
              key={p.value}
              value={p.value}
              className="h-10 flex-1 data-[state=on]:bg-accent data-[state=on]:text-accent-foreground"
            >
              {p.label}
            </ToggleGroupItem>
          ))}
        </ToggleGroup>
      </fieldset>

      <div className="flex flex-col-reverse gap-2 pt-2 sm:flex-row sm:justify-between">
        <Button type="button" variant="destructive" className="h-11 gap-2" onClick={() => onRemove(task)}>
          <Trash2 aria-hidden />
          Remover
        </Button>
        <Button type="submit" className="h-11 sm:px-6" disabled={!title.trim()}>
          Salvar
        </Button>
      </div>
    </form>
  )
}
