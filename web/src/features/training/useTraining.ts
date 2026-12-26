import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { call, type Training } from '@/api/client'
import { useToast } from '@/components/Toast'

const trainingKey = ['rotina', 'treino'] as const // o treino registra hábito: muda junto com a rotina

export function useTraining() {
  return useQuery({
    queryKey: trainingKey,
    queryFn: async () => (await call('/api/treino/resumo', {})).data,
  })
}

function useTrainingMutation<V>(mutationFn: (vars: V) => Promise<{ message: string; data: Training }>) {
  const queryClient = useQueryClient()
  const toast = useToast()
  return useMutation({
    mutationFn,
    onSuccess: ({ message, data }) => {
      queryClient.setQueryData(trainingKey, data)
      toast({ message })
      return queryClient.invalidateQueries({ queryKey: ['rotina'] })
    },
    onError: (error) => toast({ message: error.message, tone: 'error', durationMs: 8000 }),
  })
}

export async function readBackup(file: File): Promise<Record<string, unknown>> {
  let data: unknown
  try {
    data = JSON.parse(await file.text())
  } catch {
    data = null
  }
  if (typeof data !== 'object' || data === null || Array.isArray(data)) {
    throw new Error('Escolha o arquivo .json do backup do GymApp.')
  }
  return data as Record<string, unknown>
}

export function useImportTraining() {
  return useTrainingMutation(async (file: File) => call('/api/treino/importar', { backup: await readBackup(file) }))
}

export function useLinkHabit() {
  return useTrainingMutation((habitId: number | null) => call('/api/treino/ligar_habito', { habit_id: habitId }))
}
