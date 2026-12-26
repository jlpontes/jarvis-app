import { describe, expect, it } from 'vitest'
import type { AgendaEvent, DayItem } from '@/api/client'
import { formatMinutes, habitStatus, nowAndNext, withEvents } from './day'

const item = (over: Partial<DayItem>): DayItem => ({
  habit_id: 1,
  title: 'Estudo',
  note: null,
  start_time: null,
  end_time: null,
  target: 60,
  min_target: 20,
  unit: 'minutes',
  north: false,
  amount: 0,
  level: 'none',
  weekly_target: null,
  week_count: 0,
  optional: false,
  ...over,
})

describe('formatMinutes', () => {
  it.each([
    [20, '20 min'],
    [60, '1h'],
    [95, '1h35'],
    [605, '10h05'],
  ])('%s → %s', (minutes, text) => expect(formatMinutes(minutes)).toBe(text))
})

describe('habitStatus', () => {
  it('mostra a meta, o feito e a semana', () => {
    expect(habitStatus(item({}))).toBe('1h')
    expect(habitStatus(item({ amount: 20, level: 'kept' }))).toBe('20 min de 1h · mínimo mantido')
    expect(habitStatus(item({ amount: 60, level: 'full' }))).toBe('1h')
    expect(habitStatus(item({ unit: 'check', target: 1, weekly_target: 3, week_count: 3, optional: true }))).toBe(
      '3 de 3 na semana · hoje é bônus',
    )
  })
})

describe('nowAndNext', () => {
  const wake = item({ title: 'Acordar', habit_id: null, start_time: '07:55' })
  const work = item({ title: 'Trabalho', habit_id: null, start_time: '09:00', end_time: '18:00' })
  const gym = item({ title: 'Academia', start_time: '18:00', end_time: '19:00' })
  const sleep = item({ title: 'Dormir', start_time: '23:30' })
  const day = [wake, work, gym, sleep]
  const titles = (clock: string, items = day) => {
    const { current, next } = nowAndNext(items, clock)
    return [current?.title, next?.title]
  }

  it('acompanha o relógio', () => {
    expect(titles('07:00')).toEqual([undefined, 'Acordar'])
    expect(titles('08:00')).toEqual(['Acordar', 'Trabalho'])
    expect(titles('08:40')).toEqual([undefined, 'Trabalho'])
    expect(titles('12:00')).toEqual(['Trabalho', 'Academia'])
    expect(titles('18:00')).toEqual(['Academia', 'Dormir'])
    expect(titles('23:50')).toEqual(['Dormir', undefined])
  })

  it('o que já foi feito sai da frente', () => {
    expect(titles('12:00', [work, { ...gym, level: 'kept' }, sleep])).toEqual(['Trabalho', 'Dormir'])
  })

  it('numa sobreposição, vale o que começou por último', () => {
    const lunch = item({ title: 'Almoço', start_time: '12:00', end_time: '13:00' })
    expect(titles('12:30', [work, lunch])[0]).toBe('Almoço')
  })
})

const event = (over: Partial<AgendaEvent>): AgendaEvent => ({
  key: '1:x',
  id: 1,
  title: 'Cálculo',
  date: '2026-11-17',
  start_time: '19:00',
  end_time: '22:00',
  place: null,
  weekly: true,
  yearly: false,
  until: null,
  source: null,
  skipped: false,
  missed: false,
  ...over,
})

describe('withEvents', () => {
  const lesson = item({ title: 'Aula', habit_id: null, start_time: '19:00', end_time: '22:00' })
  const study = item({ title: 'Estudo', start_time: '19:00' })

  it('o compromisso toma o lugar do bloco genérico, mas nunca o de um hábito', () => {
    expect(withEvents([lesson, study], [event({})]).map((i) => i.title)).toEqual(['Estudo', 'Cálculo'])
  })

  it('o que não vai ter e o que dura o dia todo ficam fora', () => {
    const events = [event({ skipped: true }), event({ start_time: null, end_time: null })]
    expect(withEvents([lesson], events)).toEqual([lesson])
  })
})
