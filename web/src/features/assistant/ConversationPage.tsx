import { AskBox } from './AskBox'
import { ConversationTools, ScrollHere, Turns } from './Conversation'
import { useAssistant, usePendingQuestions } from './useAssistant'

/** A conversa em tela inteira. */
export function ConversationPage() {
  const assistant = useAssistant()
  const pending = usePendingQuestions()

  return (
    <section className="flex min-h-[calc(100dvh-10rem)] flex-col gap-6 md:min-h-[calc(100dvh-6.5rem)]">
      <header className="flex items-center justify-between gap-4">
        <h1 className="text-xl font-semibold tracking-tight">Conversa</h1>
        <div className="flex items-center">
          <ConversationTools />
        </div>
      </header>
      <div className="flex flex-1 flex-col gap-6">
        <Turns />
      </div>
      <div className="sticky bottom-[calc(4rem+env(safe-area-inset-bottom))] -mx-4 -mb-4 bg-background px-4 pt-2 pb-4 md:bottom-0 md:-mb-16 md:pb-6">
        <AskBox disabled={assistant.data?.enabled === false} />
      </div>
      <ScrollHere key={`${assistant.data?.turns.at(-1)?.id}-${pending.length}`} />
    </section>
  )
}
