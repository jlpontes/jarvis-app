import { describe, expect, it } from 'vitest'
import { addMonths, formatMonth } from './dates'
import { centsToInput, formatCents } from './money'

describe('dinheiro', () => {
  it('mostra centavos em reais', () => {
    expect(formatCents(123456)).toBe('R$ 1.234,56')
    expect(formatCents(5)).toBe('R$ 0,05')
    expect(formatCents(-3250)).toBe('-R$ 32,50')
  })
  it('preenche o campo de edição', () => {
    expect(centsToInput(3250)).toBe('32,50')
    expect(centsToInput(300005)).toBe('3000,05')
  })
})

describe('meses', () => {
  it('anda para frente e para trás, virando o ano', () => {
    expect(addMonths('2026-12', 1)).toBe('2027-01')
    expect(addMonths('2026-01', -1)).toBe('2025-12')
    expect(addMonths('2026-06', 0)).toBe('2026-06')
  })
  it('escreve o mês por extenso', () => {
    expect(formatMonth('2026-12')).toBe('dezembro de 2026')
  })
})
