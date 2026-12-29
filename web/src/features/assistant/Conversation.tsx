import { Trash2 } from 'lucide-react'
import { useEffect, useRef } from 'react'
import { EmptyState, ErrorState, LoadingRows } from '@/components/StatusViews'
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from '@/components/ui/alert-dialog'
import { Button } from '@/components/ui/button'
import { VoiceSheet } from '@/features/voice/VoiceSheet'
import { Thinking, TurnView, UserBubble } from './TurnView'
import { useAsk, useAssistant, useClearConversation, useOpenQuestions } from './useAssistant'

const EXAMPLES = ['Organiza meu dia', 'Quanto gastei esse mês?', 'Me lembra de pagar a luz sexta']

/** A conversa em si. É a mesma na tela inteira, na folha do celular e no painel ao lado. */
export function Turns() {
  const assistant = useAssistant()
  const ask = useAsk()
  const open = useOpenQuestions()
  const turns = assistant.data?.turns ?? []
  const off = assistant.data?.enabled === false
  const empty = assistant.data && turns.length === 0 && open.length === 0

  return (
    <>
      {assistant.isPending && <LoadingRows />}
      {assistant.isError && <ErrorState message={assistant.error.message} onRetry={() => void assistant.refetch()} />}
      {off && (
        <EmptyState title="A conversa está desligada.">
          Falta escolher o modelo de IA (JARVIS_AI_MODEL). Tarefas e dinheiro funcionam normalmente.
        </EmptyState>
      )}
      {empty && !off && (
        <div className="flex flex-col gap-4 py-6">
          <p className="text-lg font-medium text-balance">Às ordens. O que vamos resolver?</p>
          <div className="flex flex-col items-start gap-2">
            {EXAMPLES.map((example) => (
              <Button key={example} variant="outline" className="h-11 px-4 font-normal" onClick={() => ask.mutate({ text: example, spoken: false })}>
                {example}
              </Button>
            ))}
          </div>
        </div>
      )}
      {(turns.length > 0 || open.length > 0) && (
        <ol aria-label="Conversa" aria-live="polite" className="flex flex-col gap-8">
          {turns.map((turn) => (
            <TurnView key={turn.id} turn={turn} />
          ))}
          {open.map(({ key, text, working }, i) => (
            <li key={key} className="flex flex-col gap-3">
              <UserBubble>{text}</UserBubble>
              {(i === 0 || working) && <Thinking working={working} />}
            </li>
          ))}
        </ol>
      )}
    </>
  )
}

/** Deixa o fim da conversa à vista a cada pergunta, passo ou resposta. */
export function ScrollHere() {
  const last = useAssistant().data?.turns.at(-1)?.id
  const open = useOpenQuestions()
  const steps = open.reduce((sum, { working }) => sum + (working?.steps.length ?? 0), 0)
  return <ScrollOnce key={`${last}-${open.length}-${steps}`} />
}

/** Rola até aqui ao nascer. */
function ScrollOnce() {
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    // Com chaves: o Chrome novo devolve uma Promise daqui, e o React a tomaria por limpeza.
    void ref.current?.scrollIntoView({ block: 'end' })
  }, [])
  return <div ref={ref} className="-mt-6 scroll-mb-40" />
}

/** Voz e apagar a conversa. */
export function ConversationTools() {
  const { data } = useAssistant()
  const clear = useClearConversation()
  return (
    <>
      {data?.voice && <VoiceSheet />}
      {data && data.turns.length > 0 && (
        <AlertDialog>
          <AlertDialogTrigger asChild>
            <Button variant="ghost" size="icon" className="size-11 text-muted-foreground" aria-label="Apagar conversa">
              <Trash2 className="size-[18px]" aria-hidden />
            </Button>
          </AlertDialogTrigger>
          <AlertDialogContent>
            <AlertDialogHeader>
              <AlertDialogTitle>Apagar a conversa?</AlertDialogTitle>
              <AlertDialogDescription>
                Suas tarefas e seu dinheiro continuam. Pedidos sem resposta são descartados.
              </AlertDialogDescription>
            </AlertDialogHeader>
            <AlertDialogFooter>
              <AlertDialogCancel>Cancelar</AlertDialogCancel>
              <AlertDialogAction variant="destructive" onClick={() => clear.mutate()}>
                Apagar
              </AlertDialogAction>
            </AlertDialogFooter>
          </AlertDialogContent>
        </AlertDialog>
      )}
    </>
  )
}
