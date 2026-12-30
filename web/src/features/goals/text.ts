import type { Goal } from '@/api/client'
import { formatMonth } from '@/lib/dates'

/** "R$ 1.200,00 de R$ 5.000,00", ou o que falta para começar a medir. */
export function progressText(goal: Goal): string {
  if (goal.measure === 'steps') {
    if (goal.steps.length === 0) return 'Sem passos ainda'
    return `${goal.current ?? 0} de ${goal.target_text ?? ''}`
  }
  if (goal.current_text === null) return `Alvo: ${goal.target_text ?? ''}`
  // "82,1 kg de 78 kg" não diz nada: numa meta de diminuir, os dois números ficam lado a lado.
  if (isShrinking(goal)) return `Hoje: ${goal.current_text}. Alvo: ${goal.target_text ?? ''}`
  // "3 de 12 livros", e não "3 livros de 12 livros".
  const current = goal.unit ? goal.current_text.replace(` ${goal.unit}`, '') : goal.current_text
  return `${current} de ${goal.target_text ?? ''}`
}

function isShrinking({ current, target, reached }: Goal): boolean {
  if (current === null || target === null || current === target) return false
  return current > target !== reached
}

export function leftText(goal: Goal): string | null {
  if (goal.current === null || goal.reached || goal.measure === 'steps' || goal.left_text === null) return null
  return `${/^(1 |R\$ [01],)/.test(goal.left_text) ? 'Falta' : 'Faltam'} ${goal.left_text}`
}

/** PROJEÇÃO: sempre com o nome de estimativa e com a base dela. */
export function forecastText(goal: Goal): string | null {
  if (goal.forecast === null) return null
  return `Estimativa: no ritmo dos últimos ${goal.pace_days} dias, chega em ${formatMonth(goal.forecast.slice(0, 7))}`
}

/** 12050 centésimos → "120,5"; em minutos, as horas. */
export function targetToInput(goal: Goal): string {
  if (goal.target === null || goal.measure === 'steps') return ''
  if (goal.measure === 'habit' && goal.habit_unit !== 'minutes') return String(goal.target)
  const value = goal.target / (goal.measure === 'habit' ? 60 : 100)
  return String(Math.round(value * 100) / 100).replace('.', ',')
}
