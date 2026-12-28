import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { call, type ActionArgs } from '@/api/client'
import { useFinanceMutation } from '@/features/finance/useFinance'

// Sob "financas": a receita fixa das Finanças aparece aqui, e vice-versa.
export function usePayroll(month: string) {
  return useQuery({
    queryKey: ['financas', 'salario', month],
    queryFn: async () => (await call('/api/salario/ver', { month })).data,
    placeholderData: keepPreviousData,
  })
}

export const useSaveTerms = () => useFinanceMutation((args: ActionArgs<'/api/salario/definir'>) => call('/api/salario/definir', args))
export const useSaveMonth = () => useFinanceMutation((args: ActionArgs<'/api/salario/mes'>) => call('/api/salario/mes', args))
