import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { call } from '@/api/client'
import { useToast } from '@/components/Toast'

// Tudo sob "rotina": quem muda a rotina já faz estas buscas de novo.
const reviewKey = (monday: string) => ['rotina', 'revisao', monday] as const

export function useRituals() {
  return useQuery({
    queryKey: ['rotina', 'rituais'],
    queryFn: async () => (await call('/api/revisao/hoje', {})).data,
  })
}

export function useReview(monday: string) {
  return useQuery({
    queryKey: reviewKey(monday),
    queryFn: async () => (await call('/api/revisao/semana', { date: monday })).data,
  })
}

export function useReviewHistory() {
  return useQuery({
    queryKey: ['rotina', 'revisoes'],
    queryFn: async () => (await call('/api/revisao/historico', {})).data,
  })
}

export function useSaveDay(onSaved: () => void) {
  const queryClient = useQueryClient()
  const toast = useToast()
  return useMutation({
    mutationFn: (text: string) => call('/api/revisao/salvar_dia', { text }),
    onSuccess: ({ message, data }) => {
      queryClient.setQueryData(['rotina', 'rituais'], data)
      void queryClient.invalidateQueries({ queryKey: ['rotina', 'revisao'] })
      toast({ message })
      onSaved()
    },
    onError: (error) => toast({ message: error.message, tone: 'error' }),
  })
}

export function useSaveReview(monday: string, onSaved: () => void) {
  const queryClient = useQueryClient()
  const toast = useToast()
  return useMutation({
    mutationFn: (args: { learned: string; focus: string }) =>
      call('/api/revisao/salvar_semana', { date: monday, ...args }),
    onSuccess: ({ message, data }) => {
      queryClient.setQueryData(reviewKey(monday), data)
      void queryClient.invalidateQueries({ queryKey: ['rotina', 'rituais'] })
      void queryClient.invalidateQueries({ queryKey: ['rotina', 'revisoes'] })
      toast({ message })
      onSaved()
    },
    onError: (error) => toast({ message: error.message, tone: 'error' }),
  })
}
