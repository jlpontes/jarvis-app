import { describe, expect, it } from 'vitest'
import { argsOf, draftOf, isReady } from './terms'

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
})
