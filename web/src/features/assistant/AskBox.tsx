import { ArrowUp, Check, Mic, Paperclip, Square, X } from 'lucide-react'
import { useCallback, useEffect, useEffectEvent, useRef, type ClipboardEvent, type DragEvent, type FormEvent, type KeyboardEvent } from 'react'
import { useNavigate } from 'react-router'
import { Button } from '@/components/ui/button'
import { ACCEPTED, handOver, pageFor } from '@/features/cards/incoming'
import { onSpoken, stopSpeaking, useSpeaking, useVoiceSettings } from '@/features/voice/speech'
import { isGoodbye } from '@/features/voice/spoken'
import { useVoice } from '@/features/voice/useVoice'
import { photoIn } from '@/lib/photo'
import { useDock } from './dock'
import { useAsk, useAssistant } from './useAssistant'

type Props = { onSent?: () => void; disabled?: boolean }

const VOICE_LABEL = { opening: 'Abrindo o microfone…', listening: 'Ouvindo…', transcribing: 'Entendendo…' }

/**
 * A caixa para falar com o Jarvis. Enter envia, Shift+Enter quebra a linha.
 * Vazia, ela mostra o microfone; a fala é enviada assim que a pessoa termina.
 * Os atalhos `/` e ⌘J valem em qualquer tela: quem escuta é o AssistantProvider.
 */
export function AskBox({ onSent, disabled = false }: Props) {
  const { draft: text, setDraft: setText, register, takeIntent } = useDock()
  const inputRef = useRef<HTMLTextAreaElement>(null)
  const fileRef = useRef<HTMLInputElement>(null)
  const navigate = useNavigate()
  const ask = useAsk()
  const canTalk = useAssistant().data?.voice === true && !disabled
  const speaking = useSpeaking()
  const [{ keepListening }] = useVoiceSettings()

  const sendSpoken = useCallback(
    (said: string, again: boolean) => {
      if (again && isGoodbye(said)) return
      ask.mutate({ text: said, spoken: true })
      onSent?.()
    },
    [ask, onSent],
  )
  const voice = useVoice(sendSpoken)
  const { state, toggle, cancel, start: listen } = voice

  // Falou a resposta até o fim: volta a ouvir, se a pessoa pediu e não está fazendo outra coisa.
  const listenAgain = useEffectEvent(() => {
    if (keepListening && canTalk && state === 'idle' && !text.trim() && document.visibilityState === 'visible') void listen(true)
  })
  useEffect(() => onSpoken(listenAgain), [])

  useEffect(() => {
    if (!canTalk) return
    const onKey = (event: globalThis.KeyboardEvent) => {
      if (event.key === 'Escape') {
        stopSpeaking()
        if (state !== 'idle') cancel()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [canTalk, state, cancel])

  useEffect(
    () =>
      register({
        focus: () => inputRef.current?.focus(),
        talk: () => (canTalk ? toggle() : inputRef.current?.focus()),
        busy: () => state !== 'idle',
      }),
    [register, canTalk, toggle, state],
  )
  // Quem abriu a conversa pode já querer escrever ou falar.
  const start = useEffectEvent(() => {
    const intent = takeIntent()
    if (intent === 'talk' && canTalk) toggle()
    else if (intent !== 'read') inputRef.current?.focus()
  })
  useEffect(() => {
    const timer = window.setTimeout(start) // depois de a folha terminar de assumir o foco
    return () => window.clearTimeout(timer)
  }, [])

  const send = () => {
    const clean = text.trim()
    if (!clean || disabled) return
    ask.mutate({ text: clean, spoken: false })
    setText('')
    onSent?.()
  }

  const take = (file: File) => {
    handOver(file)
    // O estado novo faz a tela renascer mesmo que seja a que já está aberta.
    void navigate(pageFor(file), { state: { handed: Date.now() } })
  }
  const onPaste = (event: ClipboardEvent) => {
    const photo = photoIn(event.clipboardData)
    // Texto copiado de uma página também pode trazer uma imagem: aí vale o texto.
    if (!photo || event.clipboardData.getData('text')) return
    event.preventDefault()
    take(photo)
  }
  const onDrop = (event: DragEvent) => {
    const file = event.dataTransfer.files[0]
    if (!file) return
    event.preventDefault()
    take(file)
  }

  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    // isComposing: Enter que só confirma um acento ou sugestão do teclado não envia.
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault()
      send()
    }
  }

  if (state !== 'idle') {
    return (
      <div className="flex items-center gap-2 rounded-2xl border border-primary bg-card p-1.5 shadow-xs ring-3 ring-ring/30">
        <Button variant="ghost" size="icon" className="size-11 rounded-xl" aria-label="Cancelar a gravação" onClick={cancel}>
          <X className="size-5" aria-hidden />
        </Button>
        <output className="flex min-w-0 flex-1 items-center gap-3 text-sm text-muted-foreground">
          <LevelBars level={state === 'listening' ? voice.level : 0} busy={state !== 'listening'} />
          {VOICE_LABEL[state]}
        </output>
        <Button size="icon" className="size-11 rounded-xl" aria-label="Terminar de falar" disabled={state !== 'listening'} onClick={toggle}>
          <Check className="size-5" aria-hidden />
        </Button>
      </div>
    )
  }

  return (
    <div className="flex flex-col">
      {speaking && (
        <div className="flex min-h-11 items-center gap-3 px-3 text-sm text-muted-foreground animate-in fade-in-0 motion-reduce:animate-none">
          <SpeakingBars words={speaking.words} />
          <output className="flex-1">Falando…</output>
          <Button type="button" variant="ghost" className="h-11 gap-2 px-3 text-sm text-primary" aria-label="Parar de falar" onClick={stopSpeaking}>
            <Square className="size-3.5 fill-current" aria-hidden />
            Parar
          </Button>
        </div>
      )}
      <form
        onSubmit={(event: FormEvent) => {
          event.preventDefault()
          send()
        }}
        className="flex items-end gap-2 rounded-2xl border border-input bg-card p-1.5 shadow-xs transition-colors focus-within:border-ring focus-within:ring-3 focus-within:ring-ring/30"
      >
        <Button type="button" variant="ghost" size="icon" className="-mr-2 size-11 rounded-xl text-muted-foreground" aria-label="Enviar um arquivo" title="Comprovante, fatura ou holerite: foto, PDF, CSV ou Excel" onClick={() => fileRef.current?.click()}>
          <Paperclip className="size-5" aria-hidden />
        </Button>
        <input
          ref={fileRef}
          type="file"
          accept={`${ACCEPTED},image/*`}
          aria-label="Arquivo para o Jarvis"
          className="hidden"
          onChange={(event) => {
            const file = event.target.files?.[0]
            if (file) take(file)
          }}
        />
        <label htmlFor="ask" className="sr-only">
          Falar com o Jarvis
        </label>
        <textarea
          ref={inputRef}
          id="ask"
          rows={1}
          value={text}
          disabled={disabled}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={onKeyDown}
          onPaste={onPaste}
          onDragOver={(event) => event.dataTransfer.types.includes('Files') && event.preventDefault()}
          onDrop={onDrop}
          placeholder="Fale com o Jarvis…"
          enterKeyHint="send"
          maxLength={2000}
          className="field-sizing-content max-h-40 min-h-11 min-w-0 flex-1 resize-none bg-transparent px-3 py-2.5 text-base outline-none placeholder:text-muted-foreground"
        />
        {canTalk && !text.trim() ? (
          <Button type="button" size="icon" className="size-11 rounded-xl" aria-label="Falar em voz alta" title="Falar (⌘J)" onClick={toggle}>
            <Mic className="size-5" aria-hidden />
          </Button>
        ) : (
          <Button type="submit" size="icon" className="size-11 rounded-xl" aria-label="Enviar" disabled={disabled || !text.trim()}>
            <ArrowUp className="size-5" aria-hidden />
          </Button>
        )}
      </form>
    </div>
  )
}

const BARS = [0.5, 0.8, 1, 0.7, 0.4]

/** Um movimento por palavra falada de verdade. Se o aparelho não avisa as palavras, ficam paradas. */
function SpeakingBars({ words }: { words: number }) {
  return (
    <span aria-hidden className="flex h-6 items-center gap-1">
      {BARS.map((weight, i) => (
        <span
          key={weight}
          style={{ height: 6 + (words === 0 ? 0.35 : ((words * 3 + i * 2) % 5) / 4) * weight * 18 }}
          className="w-1 rounded-full bg-primary transition-[height] duration-150 motion-reduce:transition-none"
        />
      ))}
    </span>
  )
}

/** Barras que acompanham o volume da voz. */
function LevelBars({ level, busy }: { level: number; busy: boolean }) {
  const size = Math.min(1, level * 9)
  return (
    <span aria-hidden className="flex h-6 items-center gap-1">
      {BARS.map((weight, i) => (
        <span
          key={weight}
          style={{ height: busy ? 6 : 6 + size * weight * 18, animationDelay: `${i * 120}ms` }}
          className={`w-1 rounded-full bg-primary transition-[height] duration-75 ${busy ? 'animate-pulse motion-reduce:animate-none' : ''}`}
        />
      ))}
    </span>
  )
}
