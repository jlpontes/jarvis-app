import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { call, type Suggestion } from '@/api/client'
import { useToast } from '@/components/Toast'

const key = ['sugestoes'] as const

export function useSuggestions() {
  return useQuery({ queryKey: key, queryFn: async () => (await call('/api/sugestoes/listar', {})).data })
}

/** Aceitar, desfazer e dispensar. Uma sugestão pode mexer em qualquer tela: todas buscam de novo. */
export function useAnswer() {
  const queryClient = useQueryClient()
  const toast = useToast()
  const onError = (error: Error) => {
    toast({ message: error.message, tone: 'error' })
    void queryClient.invalidateQueries({ queryKey: key })
  }
  const undo = useMutation({
    mutationFn: (id: string) => call('/api/sugestoes/desfazer', { key: id }),
    onSuccess: ({ message }) => {
      toast({ message })
      void queryClient.invalidateQueries()
    },
    onError,
  })
  const accept = useMutation({
    mutationFn: (offer: Suggestion) => call('/api/sugestoes/aceitar', { key: offer.key }),
    onSuccess: ({ message, data }, offer) => {
      queryClient.setQueryData(key, data.left)
      if (offer.link) return // só abriu uma tela: nada mudou
      toast({
        message,
        durationMs: 8000,
        ...(data.can_undo && { action: { label: 'Desfazer', onClick: () => undo.mutate(offer.key) } }),
      })
      void queryClient.invalidateQueries()
    },
    onError,
  })
  const dismiss = useMutation({
    mutationFn: (args: { key: string; forever: boolean }) => call('/api/sugestoes/dispensar', args),
    onSuccess: ({ message, data }, { key: id }) => {
      queryClient.setQueryData(key, data.left)
      toast({ message, action: { label: 'Desfazer', onClick: () => undo.mutate(id) } })
    },
    onError,
  })
  return { accept, dismiss, busy: accept.isPending || dismiss.isPending || undo.isPending }
}
