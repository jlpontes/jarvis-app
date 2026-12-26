import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { call, type ActionArgs } from '@/api/client'
import { useToast } from '@/components/Toast'

const financeKey = ['financas'] as const

export function useMonthSummary(month: string) {
  return useQuery({
    queryKey: [...financeKey, 'resumo', month],
    queryFn: async () => (await call('/api/financas/resumo', { month })).data,
  })
}

export function useTransactions(month: string) {
  return useQuery({
    queryKey: [...financeKey, 'listar', month],
    queryFn: async () => (await call('/api/financas/listar', { month })).data,
  })
}

/** O que foi gasto com algo, somado em vários meses. */
export function useSpending(text: string, start: string, end: string) {
  return useQuery({
    queryKey: [...financeKey, 'buscar', text, start, end],
    queryFn: async () => (await call('/api/financas/buscar', { text: text || null, start, end, kind: 'expense' })).data,
    placeholderData: keepPreviousData,
  })
}

export function useCategories() {
  return useQuery({
    queryKey: [...financeKey, 'categorias'],
    queryFn: async () => (await call('/api/financas/categorias', {})).data,
  })
}

/** Sem otimismo aqui: totais e categorias são contas do servidor, e ele responde na hora. */
export function useFinanceMutation<V>(mutationFn: (vars: V) => Promise<{ message: string }>) {
  const queryClient = useQueryClient()
  const toast = useToast()
  return useMutation({
    mutationFn,
    onSuccess: ({ message }) => {
      toast({ message })
      // Sem esperar a recarga: a folha fecha na hora, e não por cima do próximo toque.
      void queryClient.invalidateQueries({ queryKey: financeKey })
    },
    onError: (error) => toast({ message: error.message, tone: 'error' }),
  })
}

export const useAddTransaction = () =>
  useFinanceMutation((args: ActionArgs<'/api/financas/add'>) => call('/api/financas/add', args))

export const useEditTransaction = () =>
  useFinanceMutation((args: ActionArgs<'/api/financas/editar'>) => call('/api/financas/editar', args))

export const useRemoveTransaction = () =>
  useFinanceMutation((id: number) => call('/api/financas/remover', { id }))
