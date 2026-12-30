import { describe, expect, it } from 'vitest'
import { moved } from './order'

describe('moved', () => {
  it('troca com o vizinho e para nas pontas', () => {
    expect(moved(['north', 'months', 'habits'], 'months', -1)).toEqual(['months', 'north', 'habits'])
    expect(moved(['north', 'months', 'habits'], 'months', 1)).toEqual(['north', 'habits', 'months'])
    expect(moved(['north', 'months'], 'north', -1)).toEqual(['north', 'months'])
    expect(moved(['north', 'months'], 'months', 1)).toEqual(['north', 'months'])
    expect(moved(['north'], 'habits', 1)).toEqual(['north'])
  })
})
