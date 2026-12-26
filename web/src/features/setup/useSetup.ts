import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { call, type ActionArgs } from '@/api/client'
import { useToast } from '@/components/Toast'

const key = ['inicio'] as const

/** O que falta contar ao Jarvis. Conferido nos dados: cadastrar por outra tela também conta. */
export function useSetup() {
  return useQuery({ queryKey: key, queryFn: async () => (await call('/api/inicio/passos', {})).data })
}

type SetupPath = '/api/inicio/pular' | '/api/inicio/esconder' | '/api/inicio/montar_rotina'

export function useSetupAction<P extends SetupPath>(path: P) {
  const queryClient = useQueryClient()
  const toast = useToast()
  return useMutation({
    mutationFn: (args: ActionArgs<P>) => call(path, args),
    onSuccess: ({ message, data }) => {
      queryClient.setQueryData(key, data)
      void queryClient.invalidateQueries({ queryKey: ['rotina'] })
      toast({ message })
    },
    onError: (error) => toast({ message: error.message, tone: 'error' }),
  })
}
