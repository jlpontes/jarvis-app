import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { call, type ActionArgs, type Portfolio } from '@/api/client'
import { useToast } from '@/components/Toast'

const investmentsKey = ['financas', 'investimentos'] as const

export function useInvestments() {
  return useQuery({
    queryKey: investmentsKey,
    queryFn: async () => (await call('/api/investimentos/resumo', {})).data,
  })
}

const yieldsKey = ['financas', 'juros'] as const

/** Quanto rende por mês, ao lado do CDI e da inflação. */
export function useYields() {
  return useQuery({
    queryKey: yieldsKey,
    queryFn: async () => (await call('/api/investimentos/juros', {})).data,
  })
}

type Path =
  | '/api/investimentos/novo'
  | '/api/investimentos/movimentar'
  | '/api/investimentos/atualizar'
  | '/api/investimentos/editar'
  | '/api/investimentos/aporte_automatico'
  | '/api/investimentos/remover_movimento'
  | '/api/investimentos/remover'
  | '/api/investimentos/definir_cdi'

/** Toda mudança devolve a carteira inteira: a tela já troca pelo que o servidor calculou. */
export function useInvest<P extends Path>(path: P) {
  const queryClient = useQueryClient()
  const toast = useToast()
  return useMutation({
    mutationFn: async (args: ActionArgs<P>) => (await call(path, args)) as { message: string; data: Portfolio },
    onSuccess: ({ message, data }) => {
      queryClient.setQueryData(investmentsKey, data)
      void queryClient.invalidateQueries({ queryKey: yieldsKey })
      void queryClient.invalidateQueries({ queryKey: ['financas', 'salario'] }) // o aporte da previdência aparece lá
      toast({ message })
    },
    onError: (error) => toast({ message: error.message, tone: 'error', durationMs: 8000 }),
  })
}
