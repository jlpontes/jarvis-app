import { skipToken, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { call, type ActionArgs } from '@/api/client'
import { useToast } from '@/components/Toast'

const MAX_BYTES = 3_000_000 // o mesmo limite do servidor

// Sob "financas": a fatura cria lançamentos, e um lançamento corrigido muda a fatura.
export function useCards(statement: number | null = null) {
  return useQuery({
    queryKey: ['financas', 'faturas', statement],
    queryFn: async () => (await call('/api/faturas/resumo', { statement })).data,
    placeholderData: (previous) => previous,
  })
}

export async function toBase64(file: File): Promise<string> {
  if (file.size > MAX_BYTES) throw new Error('Arquivo grande demais para ser uma fatura ou um extrato.')
  const bytes = new Uint8Array(await file.arrayBuffer())
  let text = ''
  // Em pedaços: passar tudo de uma vez estoura o número de argumentos.
  for (let i = 0; i < bytes.length; i += 8192) text += String.fromCharCode(...bytes.subarray(i, i + 8192))
  return btoa(text)
}

/** Lê o arquivo sem gravar nada. */
export function usePreview(file: File | null, isCard = false) {
  return useQuery({
    queryKey: ['fatura', file?.name, file?.size, file?.lastModified, isCard],
    queryFn: file ? async () => (await call('/api/faturas/ler', { name: file.name, content: await toBase64(file), is_card: isCard })).data : skipToken,
    gcTime: 0, // o conteúdo da fatura não fica guardado na tela
    refetchOnWindowFocus: false,
  })
}

type ImportArgs = Omit<ActionArgs<'/api/faturas/importar'>, 'name' | 'content'> & { file: File }

function useCardsMutation<V, D>(mutationFn: (vars: V) => Promise<{ message: string; data: D }>) {
  const queryClient = useQueryClient()
  const toast = useToast()
  return useMutation({
    mutationFn,
    onSuccess: ({ message }) => {
      toast({ message })
      void queryClient.invalidateQueries({ queryKey: ['financas'] })
      void queryClient.invalidateQueries({ queryKey: ['tarefas'] }) // o lembrete de pagar
    },
    onError: (error) => toast({ message: error.message, tone: 'error', durationMs: 8000 }),
  })
}

export const useImportStatement = () =>
  useCardsMutation(async ({ file, ...args }: ImportArgs) =>
    call('/api/faturas/importar', { ...args, name: file.name, content: await toBase64(file) }),
  )

export const useClassify = () =>
  useCardsMutation((args: ActionArgs<'/api/faturas/classificar'>) => call('/api/faturas/classificar', args))

export const useFixTotal = () =>
  useCardsMutation((args: ActionArgs<'/api/faturas/corrigir_total'>) => call('/api/faturas/corrigir_total', args))

export const useRemoveStatement = () => useCardsMutation((id: number) => call('/api/faturas/remover', { id }))
