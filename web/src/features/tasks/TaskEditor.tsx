import type { Task } from '@/api/client'
import { useToast } from '@/components/Toast'
import { formatDue, todayISO } from '@/lib/dates'
import { TaskSheet, type TaskChanges } from './TaskSheet'
import { useAddTask, useCompleteTask, useEditTask, useRemoveTask, useTasks } from './useTasks'

type Props = { id: number | null; onClose: () => void }

/** A folha de uma tarefa. Salvar e remover valem na hora, e os dois têm "Desfazer". */
export function TaskEditor({ id, onClose }: Props) {
  const tasks = useTasks()
  const edit = useEditTask()
  const remove = useRemoveTask()
  const add = useAddTask()
  const complete = useCompleteTask()
  const toast = useToast()

  const save = (task: Task, changes: TaskChanges) => {
    onClose()
    if (Object.keys(changes).length === 0) return
    const { title, due_date, due_time, priority, repeat } = task
    const undo = () => edit.mutate({ id: task.id, title, due_date, due_time, priority, repeat })
    const day = changes.due_date
    const message = day === undefined ? 'Tarefa salva.' : day ? `Prazo: ${formatDue(day, todayISO())}.` : 'Sem prazo.'
    edit.mutate({ id: task.id, ...changes }, { onSuccess: () => toast({ message, action: { label: 'Desfazer', onClick: undo } }) })
  }

  const bringBack = async ({ title, due_date, due_time, priority, repeat, done }: Task) => {
    // Uma concluída volta sem a repetição: a próxima já existe.
    const { data } = await add.mutateAsync({ title, due_date, due_time, priority, repeat: done ? null : repeat })
    if (done) complete.mutate(data)
  }

  const removeTask = (task: Task) => {
    onClose()
    remove.mutate(task, {
      onSuccess: () =>
        toast({
          message: 'Tarefa removida.',
          durationMs: 8000,
          // Se falhar, o próprio useAddTask avisa.
          action: { label: 'Desfazer', onClick: () => void bringBack(task).catch(() => {}) },
        }),
    })
  }

  return <TaskSheet task={tasks.data?.find((t) => t.id === id) ?? null} onClose={onClose} onSave={save} onRemove={removeTask} />
}
