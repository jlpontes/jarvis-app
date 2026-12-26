import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { call, type NoticeSettings } from '@/api/client'
import { useToast } from '@/components/Toast'

const settingsKey = ['avisos', 'configuracao'] as const

export function useNoticeSettings(enabled: boolean) {
  return useQuery({
    queryKey: settingsKey,
    queryFn: async () => (await call('/api/avisos/configuracao', {})).data,
    enabled,
  })
}

export function useNotices(enabled: boolean) {
  return useQuery({
    queryKey: ['avisos', 'listar'],
    queryFn: async () => (await call('/api/avisos/listar', {})).data,
    enabled,
  })
}

export type NoticeKind = keyof NoticeSettings

/** Liga um aviso na hora dada ("HH:MM") ou desliga com null. */
export function useSetNoticeTime(kind: NoticeKind) {
  const queryClient = useQueryClient()
  const toast = useToast()
  return useMutation({
    mutationFn: (time: string | null) => call('/api/avisos/configurar', { [kind]: time }),
    scope: { id: 'avisos' },
    onSuccess: ({ message, data }) => {
      queryClient.setQueryData(settingsKey, data)
      toast({ message })
    },
    onError: (error) => toast({ message: error.message, tone: 'error' }),
  })
}

export function useTestNotice() {
  const toast = useToast()
  return useMutation({
    mutationFn: () => call('/api/avisos/testar', {}),
    onSuccess: ({ message }) => toast({ message }),
    onError: (error) => toast({ message: error.message, tone: 'error' }),
  })
}
