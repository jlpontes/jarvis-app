import type { ActionArgs, PayrollTerms, Payslip } from '@/api/client'
import { centsToInput } from '@/lib/money'

/** O que está digitado no formulário do salário. */
export type TermsDraft = {
  gross: string
  weekly: string
  taxed: boolean
  dependents: string
  byRate: boolean // a previdência é uma % do bruto, e não um valor fixo
  pension: string
  other: string
  paysExtra: boolean
  extraRate: string
}

export function draftOf(terms: PayrollTerms | null): TermsDraft {
  return {
    gross: terms ? centsToInput(terms.gross_cents) : '',
    weekly: terms ? String(terms.weekly_hours) : '',
    taxed: terms?.taxed ?? true,
    dependents: String(terms?.dependents ?? 0),
    byRate: !terms?.pension_cents,
    pension: terms?.pension_rate ? String(terms.pension_rate / 100).replace('.', ',') : terms?.pension_cents ? centsToInput(terms.pension_cents) : '',
    other: terms?.other_cents ? centsToInput(terms.other_cents) : '',
    paysExtra: terms?.pays_extra ?? true,
    extraRate: String(terms?.extra_rate ?? 50),
  }
}

/** O que o holerite diz, por cima do que já estava combinado. O que ele não diz fica como estava. */
export function draftFrom(slip: Payslip, terms: PayrollTerms | null): TermsDraft {
  const known = draftOf(terms)
  return {
    ...known,
    gross: slip.gross_cents ? centsToInput(slip.gross_cents) : known.gross,
    weekly: slip.weekly_hours ? String(slip.weekly_hours) : known.weekly,
    taxed: slip.taxed,
    // Num holerite de férias ou 13º, faltam os descontos de um mês comum.
    ...(slip.usual && {
      byRate: slip.pension_rate !== null || slip.pension_cents === 0,
      pension: slip.pension_rate ? String(slip.pension_rate / 100).replace('.', ',') : slip.pension_cents ? centsToInput(slip.pension_cents) : '',
      other: slip.other_cents ? centsToInput(slip.other_cents) : '',
    }),
  }
}

export const isReady = (draft: TermsDraft) => draft.gross.trim() !== '' && draft.weekly !== ''

export function argsOf(draft: TermsDraft): ActionArgs<'/api/salario/definir'> {
  const pension = draft.pension.trim()
  const rate = draft.byRate && pension !== '' && !/^[0.,]+$/.test(pension)
  return {
    gross: draft.gross,
    weekly_hours: Number(draft.weekly),
    taxed: draft.taxed,
    dependents: Number(draft.dependents) || 0,
    // Vazio ou zero: sem previdência.
    ...(rate ? { pension_percent: pension } : { pension: draft.byRate ? '0' : pension || '0' }),
    other: draft.other.trim() || '0',
    pays_extra: draft.paysExtra,
    extra_rate: Number(draft.extraRate) || 0,
  }
}
