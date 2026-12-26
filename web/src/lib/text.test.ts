import { expect, it } from 'vitest'
import { listed } from './text'

it('escreve uma lista como se fala', () => {
  expect(listed(['Luz'])).toBe('Luz')
  expect(listed(['Luz', 'Água', 'Internet'])).toBe('Luz, Água e Internet')
})
