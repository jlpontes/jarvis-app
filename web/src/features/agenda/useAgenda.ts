import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { call, type ActionArgs } from '@/api/client'
import { useToast } from '@/components/Toast'
import { todayISO } from '@/lib/dates'

const agendaKey = ['agenda'] as const

export function useAgenda(start: string, days: number) {
  return useQuery({
    queryKey: [...agendaKey, start, days],
    queryFn: async () => (await call('/api/agenda/ver', { start, days, text: '' })).data,
  })
}

/** Sob "agenda": mudar uma aula muda a conta das faltas. */
export function useAttendance() {
  return useQuery({
    queryKey: [...agendaKey, 'faltas', todayISO()],
    queryFn: async () => (await call('/api/agenda/faltas', {})).data,
  })
}

type AgendaPath =
  | '/api/agenda/faltar'
  | '/api/agenda/criar'
  | '/api/agenda/editar'
  | '/api/agenda/remover'
  | '/api/agenda/atualizar'
  | '/api/agenda/pular'
  | '/api/agenda/voltar'

export function useAgendaAction<P extends AgendaPath>(path: P) {
  const queryClient = useQueryClient()
  const toast = useToast()
  return useMutation({
    mutationFn: (args: ActionArgs<P>) => call(path, args),
    onSuccess: ({ message }) => {
      toast({ message })
      void queryClient.invalidateQueries({ queryKey: agendaKey })
      void queryClient.invalidateQueries({ queryKey: ['rotina'] }) // um compromisso pode mudar o modo do dia
      void queryClient.invalidateQueries({ queryKey: ['sugestoes'] })
    },
    onError: (error) => toast({ message: error.message, tone: 'error' }),
  })
}
