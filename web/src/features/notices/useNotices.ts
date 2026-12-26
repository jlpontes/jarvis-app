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

/** Liga o resumo na hora dada ("HH:MM") ou desliga com null. */
export function useSetSummaryTime() {
  const queryClient = useQueryClient()
  const toast = useToast()
  return useMutation({
    mutationFn: async (time: string | null): Promise<{ message: string; data: NoticeSettings }> =>
      time ? call('/api/avisos/configurar', { summary_time: time }) : call('/api/avisos/desligar', {}),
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
