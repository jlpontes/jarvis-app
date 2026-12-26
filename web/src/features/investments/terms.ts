import type { Investment } from '@/api/client'

export const KIND_LABEL: Record<Investment['kind'], string> = {
  cdi: 'Rende % do CDI (CDB, caixinha, LCI)',
  fixed: 'Taxa fixa por ano',
  pension: 'Previdência',
  other: 'Outro (fundo, ações)',
}

/** 11000 → "110", como a pessoa digita. */
export function rateToInput(rate: number | null): string {
  return rate === null ? '' : (rate / 100).toLocaleString('pt-BR', { useGrouping: false, maximumFractionDigits: 2 })
}

export function termsOf({ kind, rate }: Pick<Investment, 'kind' | 'rate'>): string {
  if (rate === null) return kind === 'pension' ? 'previdência' : 'sem taxa combinada'
  const text = `${rateToInput(rate)}% ${kind === 'fixed' ? 'ao ano' : 'do CDI'}`
  return kind === 'pension' ? `previdência, ${text}` : text
}
