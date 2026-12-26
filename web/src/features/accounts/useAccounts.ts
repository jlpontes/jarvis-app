import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { call, type ActionArgs } from '@/api/client'
import { useToast } from '@/components/Toast'
import { toBase64 } from '@/features/cards/useCards'

// Sob "financas": o extrato cria lançamentos.
export function useAccounts() {
  return useQuery({
    queryKey: ['financas', 'extrato'],
    queryFn: async () => (await call('/api/extrato/listar', {})).data,
  })
}

/** Lê o extrato sem gravar nada. */
export function useAccountPreview(file: File) {
  return useQuery({
    queryKey: ['extrato', file.name, file.size, file.lastModified],
    queryFn: async () => (await call('/api/extrato/ler', { name: file.name, content: await toBase64(file) })).data,
    gcTime: 0, // o conteúdo do extrato não fica guardado na tela
    refetchOnWindowFocus: false,
  })
}

type ImportArgs = Omit<ActionArgs<'/api/extrato/importar'>, 'name' | 'content'> & { file: File }

function useAccountsMutation<V, D>(mutationFn: (vars: V) => Promise<{ message: string; data: D }>) {
  const queryClient = useQueryClient()
  const toast = useToast()
  return useMutation({
    mutationFn,
    onSuccess: ({ message }) => {
      toast({ message })
      void queryClient.invalidateQueries({ queryKey: ['financas'] })
    },
    onError: (error) => toast({ message: error.message, tone: 'error', durationMs: 8000 }),
  })
}

export const useImportAccount = () =>
  useAccountsMutation(async ({ file, ...args }: ImportArgs) =>
    call('/api/extrato/importar', { ...args, name: file.name, content: await toBase64(file) }),
  )

export const useRemoveAccount = () => useAccountsMutation((id: number) => call('/api/extrato/remover', { id }))
