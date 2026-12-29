import { Maximize2, X } from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { Link, useLocation } from 'react-router'
import { Button } from '@/components/ui/button'
import { Sheet, SheetContent, SheetDescription, SheetTitle } from '@/components/ui/sheet'
import { stopSpeaking } from '@/features/voice/speech'
import { isTypingTarget } from '@/lib/useFocusShortcut'
import { useMediaQuery } from '@/lib/useMediaQuery'
import { AskBox } from './AskBox'
import { ConversationTools, ScrollHere, Turns } from './Conversation'
import { DockContext, useDock, type AskHandle, type Dock, type Intent } from './dock'
import { useAssistant, usePendingQuestions } from './useAssistant'

/** A tela inteira da conversa já é o assistente: ali o painel não abre por cima. */
const FULL = '/conversa'
/** Largura em que a conversa cabe ao lado da tela, sem tapar nada. */
const WIDE = '(min-width: 1280px)'

/** Um assistente só, em volta de todas as telas: `/` escreve e ⌘J fala, onde a pessoa estiver. */
export function AssistantProvider({ children }: { children: ReactNode }) {
  const { pathname } = useLocation()
  const [asked, setAsked] = useState(false)
  const [draft, setDraft] = useState('')
  const box = useRef<AskHandle | null>(null)
  const intent = useRef<Intent>('read')
  const full = pathname === FULL
  const open = asked && !full
  const wide = useMediaQuery(WIDE)

  const show = useCallback((wanted: Intent = 'read') => {
    const mounted = box.current
    if (mounted && wanted !== 'read') {
      if (wanted === 'talk') mounted.talk()
      else mounted.focus()
      return
    }
    intent.current = wanted
    setAsked(true)
  }, [])
  const hide = useCallback(() => {
    stopSpeaking()
    setAsked(false)
  }, [])
  // A folha tapa a tela: ir para outra a fecha. O painel ao lado continua.
  const last = useRef(pathname)
  useEffect(() => {
    if (last.current !== pathname && asked && !wide) hide()
    last.current = pathname
  }, [pathname, asked, wide, hide])
  const register = useCallback((handle: AskHandle) => {
    box.current = handle
    return () => {
      if (box.current === handle) box.current = null
    }
  }, [])
  const takeIntent = useCallback(() => {
    const wanted = intent.current
    intent.current = 'read'
    return wanted
  }, [])

  useEffect(() => {
    const onKey = (event: globalThis.KeyboardEvent) => {
      if (event.defaultPrevented) return
      // Uma folha aberta (um formulário) fica com o teclado para ela.
      if (!box.current && document.querySelector('[role="dialog"]')) return
      if (event.key === '/' && !isTypingTarget(event.target)) {
        event.preventDefault()
        show('write')
      }
      if (event.key.toLowerCase() === 'j' && (event.metaKey || event.ctrlKey) && !event.shiftKey) {
        event.preventDefault()
        show('talk')
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [show])

  const dock = useMemo<Dock>(
    () => ({ open, show, hide, draft, setDraft, register, takeIntent }),
    [open, show, hide, draft, register, takeIntent],
  )
  return (
    <DockContext value={dock}>
      {children}
      <SheetDock talking={() => box.current?.busy() === true} />
    </DockContext>
  )
}

/** Celular e telas médias: uma folha por cima. */
function SheetDock({ talking }: { talking: () => boolean }) {
  const { open, hide } = useDock()
  const wide = useMediaQuery(WIDE)
  const desktop = useMediaQuery('(min-width: 768px)')
  return (
    <Sheet open={open && !wide} onOpenChange={(next) => !next && hide()}>
      <SheetContent
        side={desktop ? 'right' : 'bottom'}
        showCloseButton={false}
        onOpenAutoFocus={(event) => event.preventDefault()} // a caixa decide: só com `write` o teclado sobe
        onEscapeKeyDown={(event) => talking() && event.preventDefault()} // Esc primeiro cancela a gravação
        className={desktop ? 'w-full gap-0 sm:max-w-md' : 'gap-0 rounded-t-2xl data-[side=bottom]:h-[88dvh]'}
      >
        <SheetTitle className="sr-only">Jarvis</SheetTitle>
        <SheetDescription className="sr-only">A conversa com o Jarvis, sem sair desta tela.</SheetDescription>
        <Panel />
      </SheetContent>
    </Sheet>
  )
}

/** Tela larga: a conversa mora ao lado, e a pessoa segue usando o resto. */
export function SideDock() {
  const { open } = useDock()
  const wide = useMediaQuery(WIDE)
  if (!open || !wide) return null
  return (
    <aside aria-label="Jarvis" className="sticky top-0 flex h-dvh flex-col border-l bg-sidebar animate-in fade-in-0 duration-200 motion-reduce:animate-none">
      <Panel />
    </aside>
  )
}

function Panel() {
  const { hide } = useDock()
  const assistant = useAssistant()
  const pending = usePendingQuestions()

  return (
    <>
      <header className="flex items-center justify-between gap-2 border-b py-1.5 pr-1.5 pl-4">
        <h2 aria-hidden className="text-sm font-semibold tracking-tight">
          Jarvis
        </h2>
        <div className="flex items-center">
          <ConversationTools />
          <Button asChild variant="ghost" size="icon" className="size-11 text-muted-foreground max-md:hidden">
            <Link to={FULL} aria-label="Conversa em tela inteira" title="Tela inteira">
              <Maximize2 className="size-[18px]" aria-hidden />
            </Link>
          </Button>
          <Button variant="ghost" size="icon" className="size-11 text-muted-foreground" aria-label="Fechar o Jarvis" onClick={hide}>
            <X className="size-5" aria-hidden />
          </Button>
        </div>
      </header>
      <div className="flex min-h-0 flex-1 flex-col gap-6 overflow-y-auto overscroll-contain px-4 py-5">
        <Turns />
        <ScrollHere key={`${assistant.data?.turns.at(-1)?.id}-${pending.length}`} />
      </div>
      <div className="px-3 pt-1 pb-[max(0.75rem,env(safe-area-inset-bottom))]">
        <AskBox disabled={assistant.data?.enabled === false} />
      </div>
    </>
  )
}
