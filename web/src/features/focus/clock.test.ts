import { describe, expect, it } from 'vitest'
import { formatClock, secondsLeft } from './clock'

describe('o relógio do foco', () => {
  it('conta o que falta e para no zero', () => {
    const focus = { ends_at: '2026-12-26T15:00:00Z' }
    expect(secondsLeft(focus, new Date('2026-12-26T14:35:00Z'))).toBe(1500)
    expect(secondsLeft(focus, new Date('2026-12-26T14:59:59.400Z'))).toBe(1)
    expect(secondsLeft(focus, new Date('2026-12-26T15:10:00Z'))).toBe(0)
  })

  it('mostra as horas só quando há', () => {
    expect([0, 65, 1505, 3600, 3905].map(formatClock)).toEqual(['00:00', '01:05', '25:05', '1:00:00', '1:05:05'])
  })
})
