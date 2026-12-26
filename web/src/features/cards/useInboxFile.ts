import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useRef } from 'react'
import { call } from '@/api/client'
import { useToast } from '@/components/Toast'

/** Uma fatura que estava na pasta Jarvis-entrada. Depois de gravada, o arquivo vai para "Lidos". */
export function useInboxFile() {
  const queryClient = useQueryClient()
  const toast = useToast()
  const opened = useRef<File | null>(null)
  const open = useMutation({
    mutationFn: async (name: string) => {
      const { data } = await call('/api/entrada/abrir', { name })
      const file = new File([Uint8Array.from(atob(data.content), (c) => c.charCodeAt(0))], data.name)
      opened.current = file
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
    /** Só guarda se o arquivo gravado é o que veio da pasta. */
    putAway: (file: File) => {
      if (file === opened.current) put.mutate(file.name)
    },
  }
}
