import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { call, type ActionArgs } from '@/api/client'
import { useToast } from '@/components/Toast'

const learningKey = ['aprendizado'] as const

export function useLibrary(text: string, tag: string | null) {
  return useQuery({
    queryKey: [...learningKey, 'buscar', text, tag],
    queryFn: async () => (await call('/api/aprendizado/buscar', { text, tag })).data,
    placeholderData: keepPreviousData, // a lista não pisca enquanto a pessoa digita
  })
}

export function useRecall() {
  return useQuery({
    queryKey: [...learningKey, 'relembrar'],
    queryFn: async () => (await call('/api/aprendizado/relembrar', {})).data[0] ?? null,
  })
}

type LearningPath = '/api/aprendizado/salvar' | '/api/aprendizado/remover' | '/api/aprendizado/relembrei'

export function useLearningAction<P extends LearningPath>(path: P) {
  const queryClient = useQueryClient()
  const toast = useToast()
  return useMutation({
    mutationFn: (args: ActionArgs<P>) => call(path, args),
    onSuccess: ({ message }) => {
      toast({ message })
      void queryClient.invalidateQueries({ queryKey: learningKey })
      void queryClient.invalidateQueries({ queryKey: ['rotina', 'revisao'] })
    },
    // Ao salvar, a própria folha mostra o erro, ao lado do que foi escrito.
    onError: (error) => path !== '/api/aprendizado/salvar' && toast({ message: error.message, tone: 'error' }),
  })
}
