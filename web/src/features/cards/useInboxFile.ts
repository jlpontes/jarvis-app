import { useMutation, useQueryClient } from '@tanstack/react-query'
import { call } from '@/api/client'
import { useToast } from '@/components/Toast'
import { cameFrom, setOrigin } from './incoming'

/** Um arquivo que estava na pasta Jarvis-entrada. Depois de gravado, vai para "Lidos". */
export function useInboxFile() {
  const queryClient = useQueryClient()
  const toast = useToast()
  const open = useMutation({
    mutationFn: async (name: string) => {
      const { data } = await call('/api/entrada/abrir', { name })
      const file = new File([Uint8Array.from(atob(data.content), (c) => c.charCodeAt(0))], data.name)
      setOrigin(file, data.name)
      return file
    },
    onError: (error) => toast({ message: error.message, tone: 'error' }),
  })
  const put = useMutation({
    mutationFn: (name: string) => call('/api/entrada/guardar', { name }),
    onSettled: () => queryClient.invalidateQueries({ queryKey: ['sugestoes'] }),
  })
  return {
    open,
    /** Só guarda se o arquivo gravado veio da pasta. */
    putAway: (file: File) => {
      const name = cameFrom(file)
      if (name) put.mutate(name)
    },
  }
}
