import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { call, type ActionArgs, type DayItem, type DayPlan, type RoutineConfig } from '@/api/client'
import { useToast } from '@/components/Toast'
import { formatAmount, isKept } from './day'

const dayKey = (date: string) => ['rotina', 'dia', date] as const
const configKey = ['rotina', 'configuracao'] as const

export function useDay(date: string) {
  return useQuery({
    queryKey: dayKey(date),
    queryFn: async () => (await call('/api/rotina/dia', { date })).data,
  })
}

export function useWeek(date: string) {
  return useQuery({
    queryKey: ['rotina', 'semana', date],
    queryFn: async () => (await call('/api/rotina/semana', { date })).data,
    placeholderData: (previous) => previous, // trocar de dia não pisca a semana
  })
}

export function useRoutineConfig() {
  return useQuery({
    queryKey: configKey,
    queryFn: async () => (await call('/api/rotina/configuracao', {})).data,
  })
}

/** Toda mudança do dia devolve o dia pronto; a semana e os outros dias são buscados de novo. */
function useDayMutation<V>(mutationFn: (vars: V) => Promise<{ message: string; data: DayPlan }>) {
  const queryClient = useQueryClient()
  const toast = useToast()
  return useMutation({
    mutationFn,
    scope: { id: 'rotina' },
    onSuccess: ({ data }) => {
      queryClient.setQueryData(dayKey(data.date), data)
      return queryClient.invalidateQueries({
        queryKey: ['rotina'],
        predicate: (query) => query.queryKey[2] !== data.date || query.queryKey[1] !== 'dia',
      })
    },
    onError: (error) => toast({ message: error.message, tone: 'error' }),
  })
}

export function useCheckin() {
  return useDayMutation((args: ActionArgs<'/api/rotina/registrar'>) => call('/api/rotina/registrar', args))
}

export function useCorrect() {
  return useDayMutation((args: ActionArgs<'/api/rotina/corrigir'>) => call('/api/rotina/corrigir', args))
}

/** Um toque: cumpre a meta. Outro toque: tira o registro, com "Desfazer". */
export function useToggleHabit(date: string) {
  const checkin = useCheckin()
  const correct = useCorrect()
  const toast = useToast()
  return (item: DayItem) => {
    const habit = String(item.habit_id)
    if (!isKept(item)) {
      checkin.mutate({ habit, date, minimum: false })
      return
    }
    correct.mutate({ habit, date, amount: 0 })
    const what = item.unit === 'check' ? '' : ` (${formatAmount(item.amount, item.unit)})`
    toast({
      message: `Registro retirado: ${item.title}${what}`,
      action: { label: 'Desfazer', onClick: () => correct.mutate({ habit, date, amount: item.amount }) },
    })
  }
}

/** `mode: null` volta para o modo da semana. */
export function useChooseMode(date: string) {
  return useDayMutation((mode: number | null) =>
    mode === null
      ? call('/api/rotina/modo_automatico', { date })
      : call('/api/rotina/modo', { mode: String(mode), date }),
  )
}

/** O modo dos dias em que um compromisso acontece. Silencioso: quem salva o compromisso já avisa. */
export function useLinkAgenda() {
  const queryClient = useQueryClient()
  const toast = useToast()
  return useMutation({
    mutationFn: (args: ActionArgs<'/api/rotina/ligar_agenda'>) => call('/api/rotina/ligar_agenda', args),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['rotina'] }),
    onError: (error) => toast({ message: error.message, tone: 'error' }),
  })
}

type ConfigPath =
  | '/api/rotina/norte'
  | '/api/rotina/salvar_habito'
  | '/api/rotina/arquivar_habito'
  | '/api/rotina/salvar_modo'
  | '/api/rotina/remover_modo'
  | '/api/rotina/salvar_regra'
  | '/api/rotina/remover_regra'
  | '/api/rotina/ligar_agenda'
  | '/api/rotina/modo_feriado'

/** Salva um ajuste. Todos devolvem a configuração inteira. */
export function useSaveConfig<P extends ConfigPath>(path: P, onSaved?: () => void) {
  const queryClient = useQueryClient()
  const toast = useToast()
  return useMutation({
    mutationFn: (args: ActionArgs<P>) => call(path, args),
    onSuccess: ({ message, data }) => {
      queryClient.setQueryData(configKey, data as RoutineConfig)
      void queryClient.invalidateQueries({ queryKey: ['rotina', 'dia'] })
      void queryClient.invalidateQueries({ queryKey: ['rotina', 'semana'] })
      toast({ message })
      onSaved?.()
    },
    onError: (error) => toast({ message: error.message, tone: 'error' }),
  })
}
