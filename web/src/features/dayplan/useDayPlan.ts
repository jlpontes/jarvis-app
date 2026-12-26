import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { call } from '@/api/client'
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
