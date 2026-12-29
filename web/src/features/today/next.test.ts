import { describe, expect, it } from 'vitest'
import type { AgendaEvent, DayItem, Task } from '@/api/client'
import { dayInWords, openLines } from './next'

const task = (id: number, due_time: string | null = null, done = false) => ({ id, title: `t${id}`, due_time, done }) as Task
const event = (key: string, start_time: string | null, end_time: string | null = null, skipped = false) => ({ key, title: key, start_time, end_time, skipped }) as AgendaEvent
const habit = (habit_id: number, start_time: string | null, level: DayItem['level'] = 'none', optional = false) => ({ habit_id, start_time, level, optional }) as DayItem

const keys = (day: Partial<Parameters<typeof openLines>[0]>) =>
  openLines({ tasks: [], events: [], items: [], clock: '12:00', ...day }).map((line) => line.key)

describe('openLines', () => {
  it('põe duas tarefas na frente e não esconde o resto do dia', () => {
    const day = { tasks: [task(1), task(2, '15:00'), task(3)], events: [event('aula', '19:00')], items: [habit(9, '21:00')] }
    expect(keys(day)).toEqual(['task-2', 'task-1', 'event-aula', 'habit-9', 'task-3'])
  })

  it('tira o que já passou, o que não vai ter e o que já foi feito', () => {
    const events = [event('cedo', '08:00', '09:00'), event('agora', '11:00', '13:00'), event('sem', '14:00', null, true), event('dia', null)]
    const items = [habit(1, null, 'kept'), habit(2, null, 'none', true), habit(3, null), { ...habit(4, '10:00'), habit_id: null }]
    expect(keys({ tasks: [task(1, null, true)], events, items })).toEqual(['event-agora', 'event-dia', 'habit-3'])
  })
})

describe('dayInWords', () => {
  it('conta no singular e no plural', () => {
    expect(dayInWords(1, 3, 1)).toBe('Você tem 1 compromisso, 3 tarefas e 1 conta a pagar.')
    expect(dayInWords(0, 1, 0)).toBe('Você tem 1 tarefa.')
    expect(dayInWords(0, 0, 0)).toBe('Nada marcado para hoje.')
  })
})
