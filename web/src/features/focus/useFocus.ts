import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef } from 'react'
import { call, type ActionArgs, type Focus } from '@/api/client'
import { useToast } from '@/components/Toast'
import { useNow } from '@/lib/useNow'
import { formatClock, secondsLeft } from './clock'

const key = ['foco'] as const

export function useFocus() {
  return useQuery({
    queryKey: key,
    queryFn: async () => (await call('/api/foco/agora', {})).data.current,
    // Pode começar pela conversa ou no outro aparelho.
    refetchInterval: 60_000,
  })
}

function useFocusMutation<V>(mutationFn: (vars: V) => Promise<{ message: string; data: Focus | null }>) {
  const queryClient = useQueryClient()
  const toast = useToast()
  return useMutation({
    mutationFn,
    scope: { id: 'foco' },
    onSuccess: ({ message, data }) => {
      queryClient.setQueryData(key, data)
      toast({ message })
    },
    onError: (error) => toast({ message: error.message, tone: 'error' }),
    onSettled: () =>
      Promise.all([queryClient.invalidateQueries({ queryKey: key }), queryClient.invalidateQueries({ queryKey: ['rotina'] })]),
  })
}

export function useStartFocus() {
  return useFocusMutation(async (args: ActionArgs<'/api/foco/comecar'>) => {
    const { message, data } = await call('/api/foco/comecar', args)
    return { message, data: data.current }
  })
}

/** `keep: false` descarta sem anotar. */
export function useStopFocus() {
  return useFocusMutation(async (keep: boolean) => {
    const { message } = await call(keep ? '/api/foco/terminar' : '/api/foco/descartar', {})
    return { message, data: null }
  })
}

/** Em qualquer tela: o tempo no título da aba e, no fim, o aviso e a rotina em dia. */
export function useFocusWatch() {
  const focus = useFocus().data ?? null
  const now = useNow(focus ? 1000 : 60_000)
  const queryClient = useQueryClient()
  const toast = useToast()
  const over = focus !== null && Date.parse(focus.ends_at) <= now.getTime()
  const title = focus && !over ? `${formatClock(secondsLeft(focus, now))} · ${focus.title}` : null

  useEffect(() => {
    if (title === null) return
    const before = document.title
    document.title = title
    return () => {
      document.title = before
    }
  }, [title])

  // Terminado em outra aba, ou pela conversa: os minutos já estão no hábito.
  const id = focus?.id ?? null
  const last = useRef(id)
  useEffect(() => {
    if (last.current !== null && last.current !== id) void queryClient.invalidateQueries({ queryKey: ['rotina'] })
    last.current = id
  }, [id, queryClient])

  const told = useRef(0)
  useEffect(() => {
    if (!focus || !over || told.current === focus.id) return
    told.current = focus.id
    toast({ message: `${focus.minutes} min de ${focus.title}. Hora de uma pausa.` })
    // O servidor termina e anota quando alguém pergunta por ele.
    void queryClient.invalidateQueries({ queryKey: key }).then(() => queryClient.invalidateQueries({ queryKey: ['rotina'] }))
  }, [focus, over, queryClient, toast])
}
