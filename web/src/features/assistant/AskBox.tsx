import { ArrowUp, Check, Mic, Paperclip, Square, X } from 'lucide-react'
import { useCallback, useEffect, useRef, useState, type ClipboardEvent, type DragEvent, type FormEvent, type KeyboardEvent } from 'react'
import { useNavigate } from 'react-router'
import { Button } from '@/components/ui/button'
import { ACCEPTED, handOver } from '@/features/cards/incoming'
import { stopSpeaking, useSpeaking } from '@/features/voice/speech'
import { useVoice } from '@/features/voice/useVoice'
import { isPhoto, photoIn } from '@/lib/photo'
import { useFocusShortcut } from '@/lib/useFocusShortcut'
import { useAsk, useAssistant } from './useAssistant'

type Props = { onSent?: () => void; disabled?: boolean }

const VOICE_LABEL = { opening: 'Abrindo o microfone…', listening: 'Ouvindo…', transcribing: 'Entendendo…' }

/**
 * A caixa para falar com o Jarvis. `/` foca, Enter envia, Shift+Enter quebra a linha.
 * Vazia, ela mostra o microfone (⌘J); a fala é enviada assim que a pessoa termina.
 */
export function AskBox({ onSent, disabled = false }: Props) {
  const [text, setText] = useState('')
  const inputRef = useRef<HTMLTextAreaElement>(null)
  const fileRef = useRef<HTMLInputElement>(null)
  const navigate = useNavigate()
  const ask = useAsk()
  const canTalk = useAssistant().data?.voice === true && !disabled
  const speaking = useSpeaking()
  useFocusShortcut(inputRef)

  const sendSpoken = useCallback(
    (said: string) => {
      ask.mutate({ text: said, spoken: true })
      onSent?.()
    },
    [ask, onSent],
  )
  const voice = useVoice(sendSpoken)
  const { state, toggle, cancel } = voice

  useEffect(() => {
    if (!canTalk) return
    const onKey = (event: globalThis.KeyboardEvent) => {
      if (event.key.toLowerCase() === 'j' && (event.metaKey || event.ctrlKey) && !event.shiftKey) {
        event.preventDefault()
        toggle()
      }
      if (event.key === 'Escape') {
        stopSpeaking()
        if (state !== 'idle') cancel()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [canTalk, state, toggle, cancel])

  const send = () => {
    const clean = text.trim()
    if (!clean || disabled) return
    // Se falhar e a pessoa não digitou outra coisa, o texto volta para a caixa.
    ask.mutate({ text: clean, spoken: false }, { onError: () => setText((current) => current || clean) })
    setText('')
    onSent?.()
  }

  /** Uma foto vira lançamento; uma planilha, fatura. */
  const take = (file: File) => {
    handOver(file)
    void navigate(isPhoto(file) ? '/financas' : '/faturas')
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
    if (event.key === 'Escape') setText('')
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
    <form
      onSubmit={(event: FormEvent) => {
        event.preventDefault()
        send()
      }}
      className="flex items-end gap-2 rounded-2xl border border-input bg-card p-1.5 shadow-xs transition-colors focus-within:border-ring focus-within:ring-3 focus-within:ring-ring/30"
    >
      <Button type="button" variant="ghost" size="icon" className="-mr-2 size-11 rounded-xl text-muted-foreground" aria-label="Enviar comprovante ou fatura" title="Foto de um comprovante, ou fatura em CSV ou Excel" onClick={() => fileRef.current?.click()}>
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
      {speaking && (
        <Button type="button" variant="outline" size="icon" className="size-11 rounded-xl" aria-label="Parar de falar" onClick={stopSpeaking}>
          <Square className="size-4 fill-current" aria-hidden />
        </Button>
      )}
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
  )
}

const BARS = [0.5, 0.8, 1, 0.7, 0.4]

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
