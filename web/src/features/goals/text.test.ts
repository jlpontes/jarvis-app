import { describe, expect, it } from 'vitest'
import type { Goal } from '@/api/client'
import { forecastText, leftText, progressText, targetToInput } from './text'

const base: Goal = {
  id: 1,
  title: 'Viagem',
  why: '',
  measure: 'money',
  unit: null,
  follows: 'noted',
  investment_id: null,
  habit: null,
  habit_unit: null,
  source: 'o que você anota aqui',
  due: null,
  started: '2026-11-17',
  done_on: null,
  current: 120000,
  target: 500000,
  percent: 24,
  reached: false,
  estimated: false,
  current_text: 'R$ 1.200,00',
  target_text: 'R$ 5.000,00',
  left_text: 'R$ 3.800,00',
  needed_text: null,
  pace_days: null,
  forecast: null,
  steps: [],
  entries: [],
}

describe('metas em palavras', () => {
  it('diz quanto andou, ou só o alvo quando nada foi anotado', () => {
    expect(progressText(base)).toBe('R$ 1.200,00 de R$ 5.000,00')
    expect(progressText({ ...base, current: null, current_text: null })).toBe('Alvo: R$ 5.000,00')
  })

  it('numa meta de diminuir, mostra os dois números', () => {
    const weight: Goal = { ...base, measure: 'number', current: 8210, target: 7800, current_text: '82,1 kg', target_text: '78 kg', left_text: '4,1 kg' }
    expect(progressText(weight)).toBe('Hoje: 82,1 kg. Alvo: 78 kg')
    expect(progressText({ ...weight, current: 7700, current_text: '77 kg', reached: true })).toBe('Hoje: 77 kg. Alvo: 78 kg')
    expect(progressText({ ...base, current: 510000, current_text: 'R$ 5.100,00', reached: true })).toBe('R$ 5.100,00 de R$ 5.000,00')
    const books: Goal = { ...base, measure: 'number', unit: 'livros', current: 300, target: 1200, current_text: '3 livros', target_text: '12 livros' }
    expect(progressText(books)).toBe('3 de 12 livros')
    expect(leftText(weight)).toBe('Faltam 4,1 kg')
    expect(leftText({ ...weight, left_text: '1 kg' })).toBe('Falta 1 kg')
    expect(leftText({ ...weight, reached: true })).toBeNull()
  })

  it('conta os passos de um projeto', () => {
    const project: Goal = { ...base, measure: 'steps', current: null, target: null, current_text: null, target_text: null }
    expect(progressText(project)).toBe('Sem passos ainda')
    const step = { task_id: 1, title: 'x', due_date: null, done: true }
    expect(progressText({ ...project, steps: [step], current: 1, target: 3, target_text: '3 passos' })).toBe('1 de 3 passos')
  })

  it('a previsão sempre se chama estimativa', () => {
    expect(forecastText(base)).toBeNull()
    expect(forecastText({ ...base, forecast: '2027-03-15', pace_days: 60 })).toMatch(/^Estimativa: no ritmo dos últimos 60 dias, chega em março/)
  })

  it('o alvo volta para o campo do jeito que se escreve', () => {
    expect(targetToInput(base)).toBe('5000')
    expect(targetToInput({ ...base, measure: 'number', target: 7750 })).toBe('77,5')
    expect(targetToInput({ ...base, measure: 'habit', habit_unit: 'minutes', target: 6000 })).toBe('100')
    expect(targetToInput({ ...base, measure: 'habit', habit_unit: 'pages', target: 300 })).toBe('300')
  })
})
