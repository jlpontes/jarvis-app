import { describe, expect, it } from 'vitest'
import type { PayrollTerms, Payslip } from '@/api/client'
import { argsOf, draftFrom, draftOf, isReady } from './terms'

const filled = { ...draftOf(null), gross: '8.000,00', weekly: '40' }

describe('o formulário do salário', () => {
  it('só calcula com o bruto e as horas', () => {
    expect(isReady(draftOf(null))).toBe(false)
    expect(isReady(filled)).toBe(true)
  })

  it('manda a previdência de um jeito só', () => {
    expect(argsOf({ ...filled, pension: '5,5' })).toMatchObject({ pension_percent: '5,5' })
    expect(argsOf({ ...filled, pension: '5,5' })).not.toHaveProperty('pension')
    expect(argsOf({ ...filled, byRate: false, pension: '300' })).toMatchObject({ pension: '300' })
    // Vazio ou zero tira a previdência.
    for (const pension of ['', ' ', '0', '0,00']) expect(argsOf({ ...filled, pension })).toMatchObject({ pension: '0' })
  })

  it('completa com o holerite, e o que ele não diz fica como estava', () => {
    const slip = {
      month: '2026-11',
      gross_cents: 650000,
      weekly_hours: null,
      taxed: true,
      pension_rate: 500,
      pension_cents: null,
      other_cents: 12000,
      usual: true,
    } as unknown as Payslip
    const known = { gross_cents: 600000, weekly_hours: 40, taxed: true, dependents: 1, pension_cents: 30000, other_cents: 0, pays_extra: false, extra_rate: 50 } as unknown as PayrollTerms

    expect(draftFrom(slip, known)).toMatchObject({ gross: '6500,00', weekly: '40', dependents: '1', paysExtra: false, byRate: true, pension: '5', other: '120,00' })
    // Férias ou 13º: os descontos do holerite não são os de um mês comum.
    expect(draftFrom({ ...slip, usual: false }, known)).toMatchObject({ gross: '6500,00', byRate: false, pension: '300,00', other: '' })
  })
})
