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
      toast({ message })
    },
    onError: (error) => toast({ message: error.message, tone: 'error', durationMs: 8000 }),
  })
}
