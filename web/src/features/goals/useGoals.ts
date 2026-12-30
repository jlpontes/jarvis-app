import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { call, type ActionArgs } from '@/api/client'
import { useToast } from '@/components/Toast'

export function useGoals() {
  return useQuery({ queryKey: ['metas'], queryFn: async () => (await call('/api/metas/listar', {})).data })
}

/** A chave começa por "metas": anotar algo atualiza o gráfico também. */
export function useGoalHistory(id: number) {
  return useQuery({ queryKey: ['metas', 'historico', id], queryFn: async () => (await call('/api/metas/historico', { goal: String(id) })).data })
}

type GoalPath = '/api/metas/salvar' | '/api/metas/anotar' | '/api/metas/desanotar' | '/api/metas/passo' | '/api/metas/mudar' | '/api/metas/remover'

const DONE: Record<GoalPath, string> = {
  '/api/metas/salvar': 'Meta guardada.',
  '/api/metas/anotar': 'Anotado.',
  '/api/metas/desanotar': 'Anotação apagada.',
  '/api/metas/passo': 'Passo novo. Ele também está nas tarefas.',
  '/api/metas/mudar': 'Meta mudada.',
  '/api/metas/remover': 'Meta apagada.',
}

/** As metas se atualizam sozinhas depois de qualquer mudança (veja App.tsx). */
export function useGoalAction<P extends GoalPath>(path: P) {
  const queryClient = useQueryClient()
  const toast = useToast()
  return useMutation({
    mutationFn: (args: ActionArgs<P>) => call(path, args),
    onSuccess: () => {
      toast({ message: DONE[path] })
      if (path === '/api/metas/passo') void queryClient.invalidateQueries({ queryKey: ['tarefas'] })
    },
    // Ao salvar, o próprio formulário mostra o erro, ao lado do que foi escrito.
    onError: (error) => path !== '/api/metas/salvar' && toast({ message: error.message, tone: 'error' }),
  })
}
