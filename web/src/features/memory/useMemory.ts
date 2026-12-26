import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { call, type ActionArgs } from '@/api/client'
import { useToast } from '@/components/Toast'

const memoryKey = ['memoria'] as const

export function useMemory() {
  return useQuery({
    queryKey: memoryKey,
    queryFn: async () => (await call('/api/memoria/listar', { text: '' })).data,
  })
}

type MemoryPath = '/api/memoria/guardar' | '/api/memoria/editar' | '/api/memoria/esquecer'

export function useMemoryAction<P extends MemoryPath>(path: P) {
  const queryClient = useQueryClient()
  const toast = useToast()
  return useMutation({
    mutationFn: (args: ActionArgs<P>) => call(path, args),
    onSuccess: ({ message }) => {
      toast({ message })
      void queryClient.invalidateQueries({ queryKey: memoryKey })
    },
    onError: (error) => toast({ message: error.message, tone: 'error' }),
  })
}
