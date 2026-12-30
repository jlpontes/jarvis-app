import { useMutation, useMutationState, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef } from 'react'
import { ApiError, ask, call, clearAssistant, getAssistant, getWorking, stopAnswer, type AssistantState, type Turn } from '@/api/client'
import { useToast } from '@/components/Toast'
import { speak } from '@/features/voice/speech'
import { useDock } from './dock'
import { openQuestions, recoverAnswer, type OpenQuestion } from './open'

export const assistantKey = ['assistente'] as const
const askKey = ['assistente', 'perguntar'] as const
const workingKey = ['assistente', 'andamento'] as const
const FOLLOW_MS = 500

export function useAssistant() {
  return useQuery({ queryKey: assistantKey, queryFn: () => getAssistant() })
}

/** Coloca o turno novo no fim, ou troca o que mudou (cartão aprovado). */
export function upsertTurn(state: AssistantState | undefined, turn: Turn): AssistantState {
  const turns = state?.turns ?? []
  const known = turns.some((t) => t.id === turn.id)
  return {
    enabled: state?.enabled ?? true,
    voice: state?.voice ?? false,
    turns: known ? turns.map((t) => (t.id === turn.id ? turn : t)) : [...turns, turn],
  }
}

/** O Jarvis pode ter mexido em qualquer coisa: busca os dados das telas de novo. */
function useAfterTurn() {
  const queryClient = useQueryClient()
  return (turn: Turn) => {
    queryClient.setQueryData<AssistantState>(assistantKey, (state) => upsertTurn(state, turn))
    void queryClient.invalidateQueries({ predicate: (query) => query.queryKey[0] !== assistantKey[0] })
  }
}

export type Question = { text: string; spoken: boolean }

export function useAsk() {
  const { setDraft } = useDock()
  const afterTurn = useAfterTurn()
  const queryClient = useQueryClient()
  const toast = useToast()
  return useMutation({
    mutationKey: askKey,
    mutationFn: async ({ text, spoken }: Question) => {
      const last = queryClient.getQueryData<AssistantState>(assistantKey)?.turns.at(-1)?.id ?? 0
      try {
        return await ask(text, spoken)
      } catch (error) {
        if (!(error instanceof ApiError && error.unreachable)) throw error
        const turn = await recoverAnswer(text.trim(), last, {
          working: () => getWorking(),
          turns: async () => (await getAssistant()).turns,
          wait: () => new Promise((resolve) => setTimeout(resolve, 1000)),
        })
        if (!turn) throw error
        return turn
      }
    },
    scope: { id: 'assistente' }, // uma pergunta por vez, na ordem
    onSuccess: (turn, { spoken }) => {
      afterTurn(turn)
      if (spoken) speak(turn.reply.replaceAll('**', ''), { turn: turn.id })
      // Um "sim" digitado resolve um cartão de um turno anterior.
      void queryClient.invalidateQueries({ queryKey: assistantKey })
    },
    onError: (error, { text, spoken }) => {
      // Se a pessoa não digitou outra coisa, o texto volta para a caixa.
      if (!spoken) setDraft((current) => current || text)
      toast({ message: error.message, tone: 'error', durationMs: 8000 })
    },
  })
}

const useAsked = () =>
  useMutationState({
    filters: { mutationKey: askKey, status: 'pending' },
    select: (mutation) => (mutation.state.variables as Question).text.trim(),
  })

/** Perguntas ainda sem resposta, mesmo que tenham saído de outra tela ou de outro aparelho. */
export function useOpenQuestions(): OpenQuestion[] {
  const asked = useAsked()
  const working = useQuery({ queryKey: workingKey, queryFn: () => getWorking() })
  const turns = useAssistant().data?.turns ?? []
  return openQuestions(asked, working.data ?? [], turns.map((turn) => turn.id))
}

/** Acompanha o andamento enquanto houver algum. Usado uma vez só, em volta do app. */
export function useFollowAnswers() {
  const queryClient = useQueryClient()
  const asking = useAsked().length > 0
  const { data } = useQuery({
    queryKey: workingKey,
    queryFn: () => getWorking(),
    refetchInterval: (query) => (asking || query.state.data?.length ? FOLLOW_MS : false),
  })
  // Terminou algo que não foi esta tela que perguntou: a resposta e os dados precisam vir de novo.
  const before = useRef<number[]>([])
  useEffect(() => {
    if (!data) return
    const now = data.map((w) => w.turn_id)
    const known = queryClient.getQueryData<AssistantState>(assistantKey)?.turns ?? []
    const finished = before.current.filter((id) => !now.includes(id) && !known.some((turn) => turn.id === id))
    before.current = now
    if (finished.length > 0) void queryClient.invalidateQueries()
  }, [data, queryClient])
}

export function useStop() {
  const queryClient = useQueryClient()
  const toast = useToast()
  return useMutation({
    mutationFn: (turnId: number) => stopAnswer(turnId),
    onSettled: () => queryClient.invalidateQueries({ queryKey: workingKey }),
    onError: (error) => toast({ message: error.message, tone: 'error' }),
  })
}

export function useDecide() {
  const afterTurn = useAfterTurn()
  const queryClient = useQueryClient()
  const toast = useToast()
  return useMutation({
    mutationFn: async (args: { proposal_id: number; approve: boolean }) =>
      (await call('/api/assistant/decide', args)).data,
    onSuccess: afterTurn,
    onError: (error) => {
      toast({ message: error.message, tone: 'error' })
      void queryClient.invalidateQueries({ queryKey: assistantKey })
    },
  })
}

/** Responde de uma vez a todos os cartões abertos de uma resposta. */
export function useDecideAll() {
  const afterTurn = useAfterTurn()
  const queryClient = useQueryClient()
  const toast = useToast()
  return useMutation({
    mutationFn: async (args: { turn_id: number; approve: boolean }) => (await call('/api/assistant/decide_all', args)).data,
    onSuccess: afterTurn,
    onError: (error) => {
      toast({ message: error.message, tone: 'error' })
      void queryClient.invalidateQueries({ queryKey: assistantKey })
    },
  })
}

export function useUndo() {
  const afterTurn = useAfterTurn()
  const queryClient = useQueryClient()
  const toast = useToast()
  return useMutation({
    mutationFn: (args: { turn_id: number; position: number }) => call('/api/assistant/undo', args),
    onSuccess: ({ message, data }) => {
      afterTurn(data)
      toast({ message })
    },
    onError: (error) => {
      toast({ message: error.message, tone: 'error' })
      void queryClient.invalidateQueries({ queryKey: assistantKey })
    },
  })
}

export function useClearConversation() {
  const queryClient = useQueryClient()
  const toast = useToast()
  return useMutation({
    mutationFn: () => clearAssistant(),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: assistantKey }),
    onError: (error) => toast({ message: error.message, tone: 'error' }),
  })
}
