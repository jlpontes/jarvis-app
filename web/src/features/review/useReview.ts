import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { call, type DayItem } from '@/api/client'
import { useToast } from '@/components/Toast'

// Tudo sob "rotina": quem muda a rotina já faz estas buscas de novo.
const reviewKey = (monday: string) => ['rotina', 'revisao', monday] as const

export function useRituals(today: string) {
  return useQuery({
    queryKey: ['rotina', 'rituais', today],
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

type Closing = { day: string; text?: string; done: DayItem[]; before: string | null }

/** Fecha o dia: hábitos e nota juntos, com "Desfazer" para os dois. */
export function useCloseDay(onSaved: () => void, onUndone: () => void) {
  const queryClient = useQueryClient()
  const toast = useToast()
  const onError = (error: Error) => toast({ message: error.message, tone: 'error' })
  const refresh = () => void queryClient.invalidateQueries({ queryKey: ['rotina'] })
  const undo = useMutation({
    mutationFn: async ({ day, text, done, before }: Closing) => {
      for (const item of done) {
        await call('/api/rotina/corrigir', { habit: `#${item.habit_id}`, amount: item.amount, date: day })
      }
      if (text !== undefined) await call('/api/revisao/salvar_dia', { text: before ?? '', date: day })
    },
    onSuccess: () => {
      toast({ message: 'Desfeito.' })
      onUndone()
    },
    onError,
    onSettled: refresh,
  })
  return useMutation({
    mutationFn: ({ day, text, done }: Closing) =>
      call('/api/revisao/fechar_dia', {
        date: day,
        habits: done.map((item) => item.habit_id ?? 0),
        ...(text !== undefined && { text }),
      }),
    onSuccess: ({ message }, args) => {
      toast({ message, durationMs: 8000, action: { label: 'Desfazer', onClick: () => undo.mutate(args) } })
      refresh()
      onSaved()
    },
    onError,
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
