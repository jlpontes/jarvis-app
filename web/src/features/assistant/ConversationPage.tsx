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
import { AskBox } from './AskBox'
import { Thinking, TurnView, UserBubble } from './TurnView'
import { useAsk, useAssistant, useClearConversation, usePendingQuestions } from './useAssistant'

const EXAMPLES = ['O que tenho para hoje?', 'Me lembra de pagar a luz sexta', 'Quanto gastei esse mês?']

function ScrollHere() {
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    // Com chaves: o Chrome novo devolve uma Promise daqui, e o React a tomaria por limpeza.
    void ref.current?.scrollIntoView({ block: 'end' })
  }, [])
  return <div ref={ref} className="-mt-6 scroll-mb-40" />
}

export function ConversationPage() {
  const assistant = useAssistant()
  const ask = useAsk()
  const clear = useClearConversation()
  const pending = usePendingQuestions()
  const turns = assistant.data?.turns ?? []

  const off = assistant.data?.enabled === false
  const empty = assistant.data && turns.length === 0 && pending.length === 0

  return (
    <section className="flex min-h-[calc(100dvh-10rem)] flex-col gap-6 md:min-h-[calc(100dvh-6.5rem)]">
      <header className="flex items-center justify-between gap-4">
        <h1 className="text-xl font-semibold tracking-tight">Conversa</h1>
        <div className="flex items-center">
          {assistant.data?.voice && <VoiceSheet />}
          {turns.length > 0 && (
          <AlertDialog>
            <AlertDialogTrigger asChild>
              <Button variant="ghost" size="icon" className="size-10 text-muted-foreground" aria-label="Apagar conversa">
                <Trash2 className="size-[18px]" aria-hidden />
              </Button>
            </AlertDialogTrigger>
            <AlertDialogContent>
              <AlertDialogHeader>
                <AlertDialogTitle>Apagar a conversa?</AlertDialogTitle>
                <AlertDialogDescription>
                  Suas tarefas e finanças continuam. Pedidos sem resposta são descartados.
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
        </div>
      </header>

      <div className="flex flex-1 flex-col gap-6">
        {assistant.isPending && <LoadingRows />}
        {assistant.isError && (
          <ErrorState message={assistant.error.message} onRetry={() => void assistant.refetch()} />
        )}
        {off && (
          <EmptyState title="A conversa está desligada.">
            Falta escolher o modelo de IA (JARVIS_AI_MODEL). Tarefas e finanças funcionam normalmente.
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
        {(turns.length > 0 || pending.length > 0) && (
          <ol aria-live="polite" className="flex flex-col gap-8">
            {turns.map((turn) => (
              <TurnView key={turn.id} turn={turn} />
            ))}
            {pending.map((text, i) => (
              <li key={`pending-${i}`} className="flex flex-col gap-3">
                <UserBubble>{text}</UserBubble>
                {i === 0 && <Thinking />}
              </li>
            ))}
          </ol>
        )}
      </div>

      <div className="sticky bottom-[calc(4rem+env(safe-area-inset-bottom))] -mx-4 -mb-4 bg-background px-4 pt-2 pb-4 md:bottom-0 md:-mb-16 md:pb-6">
        <AskBox disabled={off} />
      </div>
      {/* A chave muda a cada pergunta ou resposta: o componente renasce e rola até o fim. */}
      <ScrollHere key={`${turns.at(-1)?.id}-${pending.length}`} />
    </section>
  )
}
