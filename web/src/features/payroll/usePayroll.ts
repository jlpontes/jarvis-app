import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { call, type ActionArgs } from '@/api/client'
import { useFinanceMutation } from '@/features/finance/useFinance'
import { argsOf, isReady, type TermsDraft } from './terms'

// Sob "financas": a receita fixa das Finanças aparece aqui, e vice-versa.
export function usePayroll(month: string) {
  return useQuery({
    queryKey: ['financas', 'salario', month],
    queryFn: async () => (await call('/api/salario/ver', { month })).data,
    placeholderData: keepPreviousData,
  })
}

/** O líquido do que está digitado. O servidor calcula e não guarda. */
export function usePreview(draft: TermsDraft) {
  return useQuery({
    enabled: isReady(draft),
    queryKey: ['financas', 'salario', 'simular', draft],
    queryFn: async () => (await call('/api/salario/simular', argsOf(draft))).data,
    placeholderData: keepPreviousData,
    retry: false,
  })
}

export const useSaveIncome = () => useFinanceMutation((args: ActionArgs<'/api/salario/receita'>) => call('/api/salario/receita', args))
export const useSaveTerms = () => useFinanceMutation((args: ActionArgs<'/api/salario/definir'>) => call('/api/salario/definir', args))
export const useSavePayslip = () => useFinanceMutation((args: ActionArgs<'/api/salario/holerite'>) => call('/api/salario/holerite', args))
export const useSaveMonth = () => useFinanceMutation((args: ActionArgs<'/api/salario/mes'>) => call('/api/salario/mes', args))
