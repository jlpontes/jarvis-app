import type { AgendaEvent, DayItem, Task } from '@/api/client'
import { isKept } from '@/features/routine/day'

export type Line =
  | { kind: 'task'; key: string; task: Task }
  | { kind: 'event'; key: string; event: AgendaEvent }
  | { kind: 'habit'; key: string; item: DayItem }

type Day = { tasks: readonly Task[]; events: readonly AgendaEvent[]; items: readonly DayItem[]; clock: string }

/** Sem hora vai para o fim. Comparação simples: em localeCompare, '~' viria antes dos números. */
function byTime(a: string | null | undefined, b: string | null | undefined): number {
  const [x, y] = [a ?? '~', b ?? '~']
  return x < y ? -1 : x > y ? 1 : 0
}

/**
 * O que ainda pede atenção hoje, na ordem em que aparece. Até duas tarefas vêm na frente: hábitos e
 * compromissos com hora já estão no cartão “Agora”. Feito, sai da lista e o próximo entra.
 */
export function openLines({ tasks, events, items, clock }: Day): Line[] {
  const todo = tasks
    .filter((task) => !task.done)
    .toSorted((a, b) => byTime(a.due_time, b.due_time)) // estável: sem hora, vale a ordem que veio
    .map((task): Line => ({ kind: 'task', key: `task-${task.id}`, task }))
  const ahead = events
    .filter((event) => !event.skipped && (event.start_time === null || (event.end_time ?? event.start_time) > clock))
    .toSorted((a, b) => byTime(a.start_time, b.start_time))
    .map((event): Line => ({ kind: 'event', key: `event-${event.key}`, event }))
  const habits = items
    .filter((item) => item.habit_id !== null && !isKept(item) && !item.optional)
    .toSorted((a, b) => byTime(a.start_time, b.start_time))
    .map((item): Line => ({ kind: 'habit', key: `habit-${item.habit_id}`, item }))
  return [...todo.slice(0, 2), ...ahead, ...habits, ...todo.slice(2)]
}

const count = (n: number, one: string, many: string) => (n === 0 ? null : `${n} ${n === 1 ? one : many}`)

/** A frase sob a saudação: só contagens do que está cadastrado. */
export function dayInWords(events: number, tasks: number, bills: number): string {
  const parts = [count(events, 'compromisso', 'compromissos'), count(tasks, 'tarefa', 'tarefas'), count(bills, 'conta a pagar', 'contas a pagar')].filter(
    (part) => part !== null,
  )
  if (parts.length === 0) return 'Nada marcado para hoje.'
  const last = parts.pop()
  return `Você tem ${parts.length ? `${parts.join(', ')} e ${last}` : last}.`
}
