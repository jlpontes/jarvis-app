import { describe, expect, it } from 'vitest'
import { addDays, formatDue, formatMoment, groupTasks, repeatChoices, todayISO } from './dates'

describe('formatDue', () => {
  const today = '2026-11-17' // terça

  it.each([
    ['2026-11-17', 'hoje'],
    ['2026-11-18', 'amanhã'],
    ['2026-11-16', 'ontem'],
    ['2026-11-20', 'sex 20/11'],
    ['2026-11-01', 'dom 01/11'],
    ['2027-01-04', 'seg 04/01/2027'],
  ])('%s → %s', (iso, expected) => {
    expect(formatDue(iso, today)).toBe(expected)
  })
})

describe('repeatChoices', () => {
  it('oferece as do dia e guarda a atual', () => {
    expect(repeatChoices('2026-11-21', null)).toEqual(['todo dia', 'todo dia útil', 'todo sábado', 'todo dia 21'])
    expect(repeatChoices('2026-11-17', 'a cada 10 dias')[0]).toBe('a cada 10 dias')
    expect(repeatChoices('2026-11-17', 'toda terça')).toHaveLength(4)
  })
})

describe('addDays / todayISO', () => {
  it('atravessa mês e ano', () => {
    expect(addDays('2026-12-31', 1)).toBe('2027-01-01')
    expect(addDays('2026-03-01', -1)).toBe('2026-02-28')
  })

  it('usa o dia local', () => {
    expect(todayISO(new Date(2026, 10, 17, 23, 59))).toBe('2026-11-17')
  })
})

const t = (id: number, due_date: string | null, done = false, done_at: string | null = null) => ({
  id,
  due_date,
  due_time: null as string | null,
  done,
  done_at,
})

describe('groupTasks', () => {
  it('separa nas cinco seções', () => {
    const groups = groupTasks(
      [
        t(1, '2026-11-10'),
        t(2, '2026-11-17'),
        t(3, '2026-11-25'),
        t(4, '2026-11-18'),
        t(5, null),
        t(6, '2026-11-01', true, '2026-11-02T10:00:00Z'),
        t(7, null, true, '2026-11-05T10:00:00Z'),
      ],
      '2026-11-17',
    )
    expect(groups.overdue.map((x) => x.id)).toEqual([1])
    expect(groups.today.map((x) => x.id)).toEqual([2])
    expect(groups.upcoming.map((x) => x.id)).toEqual([4, 3])
    expect(groups.noDate.map((x) => x.id)).toEqual([5])
    expect(groups.done.map((x) => x.id)).toEqual([7, 6])
  })
})

describe('hora do aviso', () => {
  it('aparece depois do dia', () => {
    expect(formatDue('2026-11-17', '2026-11-17', '15:00')).toBe('hoje 15:00')
    expect(formatDue('2026-11-17', '2026-11-17')).toBe('hoje')
  })

  it('ordena as próximas: com hora primeiro, sem hora no fim do dia', () => {
    const tasks = [
      t(1, '2026-11-20'),
      { ...t(2, '2026-11-20'), due_time: '15:00' },
      { ...t(3, '2026-11-20'), due_time: '09:00' },
      t(4, '2026-11-19'),
    ]
    expect(groupTasks(tasks, '2026-11-17').upcoming.map((x) => x.id)).toEqual([4, 3, 2, 1])
  })

  it('mostra um instante UTC na hora local', () => {
    const now = new Date(2026, 10, 17, 18, 0)
    expect(formatMoment(new Date(2026, 10, 17, 15, 5).toISOString(), now)).toBe('hoje 15:05')
  })
})
