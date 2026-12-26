import { describe, expect, it } from 'vitest'
import { rateToInput, termsOf } from './terms'

describe('termsOf', () => {
  it('mostra a taxa como a pessoa fala', () => {
    expect(termsOf({ kind: 'cdi', rate: 11000 })).toBe('110% do CDI')
    expect(termsOf({ kind: 'fixed', rate: 1250 })).toBe('12,5% ao ano')
    expect(termsOf({ kind: 'pension', rate: null })).toBe('previdência')
    expect(termsOf({ kind: 'other', rate: null })).toBe('sem taxa combinada')
  })
  it('volta para o campo sem separador de milhar', () => {
    expect(rateToInput(100_000)).toBe('1000')
    expect(rateToInput(null)).toBe('')
  })
})
