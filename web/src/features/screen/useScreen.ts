import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { call, type Block } from '@/api/client'
import { useToast } from '@/components/Toast'

const key = ['tela'] as const

export function useBlocks() {
  return useQuery({ queryKey: key, queryFn: async () => (await call('/api/tela/ver', {})).data.blocks })
}

/** Aparece na hora; se não der para guardar, volta como estava. */
export function useSaveBlocks() {
  const queryClient = useQueryClient()
  const toast = useToast()
  return useMutation({
    mutationFn: async (blocks: Block[]) => (await call('/api/tela/guardar', { blocks })).data.blocks,
    scope: { id: 'tela' }, // toques seguidos chegam na ordem
    onMutate: async (blocks) => {
      await queryClient.cancelQueries({ queryKey: key })
      queryClient.setQueryData(key, blocks)
    },
    onError: (error) => {
      toast({ message: error.message, tone: 'error' })
      void queryClient.invalidateQueries({ queryKey: key })
    },
  })
}
