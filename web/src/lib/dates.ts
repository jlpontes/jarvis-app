/** Datas como `YYYY-MM-DD` (o formato do contrato). "Hoje" é o dia local do navegador. */

const WEEKDAYS = ['dom', 'seg', 'ter', 'qua', 'qui', 'sex', 'sáb']

function pad(n: number): string {
  return String(n).padStart(2, '0')
}

export function toISODate(date: Date): string {
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
}

export function todayISO(now: Date = new Date()): string {
  return toISODate(now)
}

function parseISODate(iso: string): Date {
  const [y, m, d] = iso.split('-').map(Number)
  return new Date(y, m - 1, d)
}

export function addDays(iso: string, days: number): string {
  const date = parseISODate(iso)
  date.setDate(date.getDate() + days)
  return toISODate(date)
}

/** A segunda-feira da semana desse dia. */
export function mondayOf(iso: string): string {
  return addDays(iso, -weekdayOf(iso))
}

/** `9 a 15 de novembro` ou `30 de novembro a 6 de dezembro`, a partir da segunda-feira. */
export function formatWeek(monday: string): string {
  const [start, end] = [parseISODate(monday), parseISODate(addDays(monday, 6))]
  const last = `${end.getDate()} de ${MONTHS[end.getMonth()]}`
  return start.getMonth() === end.getMonth()
    ? `${start.getDate()} a ${last}`
    : `${start.getDate()} de ${MONTHS[start.getMonth()]} a ${last}`
}

/** Dia da semana com 0 = segunda, como no servidor. */
export function weekdayOf(iso: string): number {
  return (parseISODate(iso).getDay() + 6) % 7
}

export const WEEKDAYS_FROM_MONDAY = ['seg', 'ter', 'qua', 'qui', 'sex', 'sáb', 'dom']

const LONG_WEEKDAYS = ['segunda', 'terça', 'quarta', 'quinta', 'sexta', 'sábado', 'domingo']

/** As repetições mais comuns para uma tarefa desse dia, e a atual. O servidor entende outras. */
export function repeatChoices(due: string, current: string | null): string[] {
  const weekday = weekdayOf(due)
  const weekly = `${weekday > 4 ? 'todo' : 'toda'} ${LONG_WEEKDAYS[weekday]}`
  const usual = ['todo dia', 'todo dia útil', weekly, `todo dia ${Number(due.slice(8))}`]
  return current && !usual.includes(current) ? [current, ...usual] : usual
}

/** `17/11/2026` */
export function formatFullDate(iso: string): string {
  return iso.split('-').toReversed().join('/')
}

/** O relógio local como `HH:MM`. */
export function clockOf(now: Date): string {
  return `${pad(now.getHours())}:${pad(now.getMinutes())}`
}

/** O prazo com a hora, se houver: `hoje 15:00`, `sex 20/11`. */
export function formatDue(iso: string, today: string, time: string | null = null): string {
  const day = formatDay(iso, today)
  return time ? `${day} ${time}` : day
}

/** `hoje`, `amanhã`, `ontem` ou `sex 20/11` (com o ano quando não é o ano corrente). */
function formatDay(iso: string, today: string): string {
  if (iso === today) return 'hoje'
  if (iso === addDays(today, 1)) return 'amanhã'
  if (iso === addDays(today, -1)) return 'ontem'
  const date = parseISODate(iso)
  const base = `${WEEKDAYS[date.getDay()]} ${pad(date.getDate())}/${pad(date.getMonth() + 1)}`
  return iso.slice(0, 4) === today.slice(0, 4) ? base : `${base}/${date.getFullYear()}`
}

type Groupable = { due_date: string | null; due_time: string | null; done: boolean; done_at: string | null }

export type TaskGroups<T> = {
  overdue: T[]
  today: T[]
  upcoming: T[]
  noDate: T[]
  done: T[]
}

/**
 * Separa as tarefas nas seções da tela. Mantém a ordem do servidor (prioridade) dentro de cada
 * seção; "Próximas" fica por data e hora, e "Concluídas" pela conclusão mais recente.
 */
export function groupTasks<T extends Groupable>(tasks: readonly T[], today: string): TaskGroups<T> {
  const groups: TaskGroups<T> = { overdue: [], today: [], upcoming: [], noDate: [], done: [] }
  for (const task of tasks) {
    if (task.done) groups.done.push(task)
    else if (task.due_date === null) groups.noDate.push(task)
    else if (task.due_date < today) groups.overdue.push(task)
    else if (task.due_date === today) groups.today.push(task)
    else groups.upcoming.push(task)
  }
  // sort é estável: empates mantêm a ordem do servidor.
  // Sem hora vai para o fim do dia: '~' vem depois de qualquer número.
  const when = (task: T) => `${task.due_date} ${task.due_time ?? '~'}`
  groups.upcoming.sort((a, b) => (when(a) < when(b) ? -1 : when(a) > when(b) ? 1 : 0))
  groups.done.sort((a, b) => (b.done_at ?? '').localeCompare(a.done_at ?? ''))
  return groups
}

/** Data e hora de um instante UTC, no fuso do navegador: `hoje 15:00`. */
export function formatMoment(iso: string, now: Date = new Date()): string {
  const date = new Date(iso)
  return formatDue(toISODate(date), todayISO(now), `${pad(date.getHours())}:${pad(date.getMinutes())}`)
}

const MONTHS = [
  'janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho',
  'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro',
]

/** `nov`, de uma data ou mês. */
export function shortMonth(iso: string): string {
  return MONTHS[Number(iso.slice(5, 7)) - 1].slice(0, 3)
}

/** Meses como `YYYY-MM`. */
export function addMonths(month: string, count: number): string {
  const [year, m] = month.split('-').map(Number)
  const date = new Date(year, m - 1 + count, 1)
  return toISODate(date).slice(0, 7)
}

export function formatMonth(month: string): string {
  const [year, m] = month.split('-').map(Number)
  return `${MONTHS[m - 1]} de ${year}`
}
