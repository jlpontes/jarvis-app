import { expect, test } from 'vitest'
import { formatHours, hoursToInput } from './hours'

test('as horas aparecem como a pessoa digita', () => {
  expect([10110, 10080, 5].map(hoursToInput)).toEqual(['168:30', '168', '0:05'])
  expect([510, 480].map(formatHours)).toEqual(['8h30', '8h'])
})
