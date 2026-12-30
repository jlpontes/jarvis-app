import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { call, type ActionArgs, type Slot } from '@/api/client'
import { useToast } from '@/components/Toast'
import { useAgenda } from '@/features/agenda/useAgenda'
import { useDay } from '@/features/routine/useRoutine'
import { useTasks } from '@/features/tasks/useTasks'
import { useNow } from '@/lib/useNow'

const EVERY = 10 * 60_000

/** O plano depende das tarefas, da rotina, da agenda e do relógio: muda junto com eles. */
export function useDayPlan(today: string) {
  const tasks = useTasks().dataUpdatedAt
  const day = useDay(today).dataUpdatedAt
  const agenda = useAgenda(today, 2).dataUpdatedAt
  const moment = Math.floor(useNow(60_000).getTime() / EVERY)
  return useQuery({
    queryKey: ['plano', today, tasks, day, agenda, moment],
    queryFn: async () => (await call('/api/plano/dia', { date: today })).data,
    placeholderData: keepPreviousData,
    enabled: tasks > 0 && day > 0,
    gcTime: 60_000,
  })
}

/** Marca o que o Jarvis encaixou: hora nas tarefas, e os hábitos na agenda. Um Desfazer para tudo. */
export function useMarkPlan() {
  const queryClient = useQueryClient()
  const toast = useToast()
  const refresh = () => queryClient.invalidateQueries({ predicate: ({ queryKey }) => queryKey[0] !== 'assistente' })
  const onError = (error: Error) => toast({ message: error.message, tone: 'error' })
  const unmark = useMutation({
    mutationFn: (undo: ActionArgs<'/api/plano/desmarcar'>) => call('/api/plano/desmarcar', undo),
    onSuccess: ({ message }) => toast({ message }),
    onError,
    onSettled: refresh,
  })
  return useMutation({
    mutationFn: ({ date, slots }: { date: string; slots: Slot[] }) =>
      call('/api/plano/marcar', {
        date,
        slots: slots.flatMap(({ kind, id, title, start, end, proposed }) => (proposed && id !== null ? [{ kind, id, title, start, end }] : [])),
      }),
    onSuccess: ({ message, data }) =>
      toast({ message, action: data.marked.length > 0 ? { label: 'Desfazer', onClick: () => unmark.mutate(data.undo) } : undefined }),
    onError,
    onSettled: refresh,
  })
}
