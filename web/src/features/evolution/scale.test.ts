import { describe, expect, it } from 'vitest'
import type { ChartPoint, Series } from '@/api/client'
import { firstShown } from './SeriesChart'
import { heightOf, scaleOf, segments } from './scale'

const point = (value: number | null, estimated = false): ChartPoint => ({ start: '2026-11-16', end: '2026-11-22', value, text: '', estimated, open: false })
const open = (value: number): ChartPoint => ({ ...point(value), open: true })
const bars = (...points: ChartPoint[]): Series => ({ key: 'tasks', title: '', form: 'bars', unit: 'amount', points, notes: [], target: null })
const labels = (...args: Parameters<typeof scaleOf>) => scaleOf(...args).ticks.map((tick) => tick.label)

describe('o eixo', () => {
  it('barras partem do zero, com números redondos', () => {
    expect(labels({ form: 'bars', unit: 'amount', points: [point(4), point(7)], target: null })).toEqual(['0', '5', '10'])
    expect(labels({ form: 'bars', unit: 'amount', points: [point(1)], target: null })).toEqual(['0', '1'])
    expect(labels({ form: 'bars', unit: 'amount', points: [point(0), point(null)], target: null })).toEqual(['0', '1'])
  })

  it('minutos viram horas quando são muitos', () => {
    expect(labels({ form: 'bars', unit: 'minutes', points: [point(340)], target: null })).toEqual(['0', '2h', '4h', '6h'])
    expect(labels({ form: 'bars', unit: 'minutes', points: [point(45)], target: null })).toEqual(['0', '20 min', '40 min', '60 min'])
  })

  it('uma linha pode não partir do zero, e o alvo cabe nela', () => {
    expect(labels({ form: 'line', unit: 'money', points: [point(1_000_000), point(1_030_000)], target: null })).toEqual(['10 mil', '10,1 mil', '10,2 mil', '10,3 mil'])
    const weight = scaleOf({ form: 'line', unit: 'hundredths', points: [point(8520), point(8210)], target: { value: 7800, text: '78 kg' } })
    expect(weight.low).toBeLessThanOrEqual(7800)
    expect(weight.high).toBeGreaterThanOrEqual(8520)
    expect(labels({ form: 'line', unit: 'money', points: [point(80_000)], target: { value: 600_000, text: '' } })[0]).toBe('0')
  })

  it('milhares se escrevem de um jeito só no mesmo eixo', () => {
    expect(labels({ form: 'line', unit: 'money', points: [point(800_000), point(1_512_591)], target: null })).toEqual(['5 mil', '10 mil', '15 mil', '20 mil'])
  })

  it('um valor só não quebra a conta', () => {
    const flat = scaleOf({ form: 'line', unit: 'money', points: [point(940_000), point(940_000)], target: null })
    expect(flat.high).toBeGreaterThan(flat.low)
    expect(heightOf(940_000, flat)).toBeGreaterThanOrEqual(0)
    expect(heightOf(940_000, flat)).toBeLessThanOrEqual(100)
  })
})

describe('a linha', () => {
  it('não liga o que não tem registro e separa a estimativa', () => {
    const points = [point(null), point(100), point(200), point(300, true), point(400, true)]
    const found = segments(points, scaleOf({ form: 'line', unit: 'money', points, target: null }))
    expect(found.map((part) => [part.estimated, part.path.split('L').length - 1])).toEqual([
      [false, 1],
      [true, 2],
    ])
  })
})

describe('o que abre escrito', () => {
  it('a semana que mal começou não abre com zero', () => {
    expect(firstShown(bars(point(4), open(0)))).toBe(0)
    expect(firstShown(bars(point(4), open(2)))).toBe(1)
    expect(firstShown(bars(point(4), point(0)))).toBe(1)
    expect(firstShown(bars(point(null), open(0)))).toBe(1)
    expect(firstShown(bars(point(null)))).toBe(-1)
  })
})
