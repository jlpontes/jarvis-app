import { ArrowUp } from 'lucide-react'
import { useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import { Button } from '@/components/ui/button'
import { useFocusShortcut } from '@/lib/useFocusShortcut'
import { useAsk } from './useAssistant'

type Props = { onSent?: () => void; disabled?: boolean }

/** A caixa para falar com o Jarvis. `/` ou ⌘K foca, Enter envia, Shift+Enter quebra a linha. */
export function AskBox({ onSent, disabled = false }: Props) {
  const [text, setText] = useState('')
  const inputRef = useRef<HTMLTextAreaElement>(null)
  const ask = useAsk()
  useFocusShortcut(inputRef)

  const send = () => {
    const clean = text.trim()
    if (!clean || disabled) return
    // Se falhar e a pessoa não digitou outra coisa, o texto volta para a caixa.
    ask.mutate(clean, { onError: () => setText((current) => current || clean) })
    setText('')
    onSent?.()
  }

  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    // isComposing: Enter que só confirma um acento ou sugestão do teclado não envia.
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault()
      send()
    }
    if (event.key === 'Escape') setText('')
  }

  return (
    <form
      onSubmit={(event: FormEvent) => {
        event.preventDefault()
        send()
      }}
      className="flex items-end gap-2 rounded-2xl border border-input bg-card p-1.5 shadow-xs transition-colors focus-within:border-ring focus-within:ring-3 focus-within:ring-ring/30"
    >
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
        placeholder="Fale com o Jarvis…"
        enterKeyHint="send"
        maxLength={2000}
        className="field-sizing-content max-h-40 min-h-11 min-w-0 flex-1 resize-none bg-transparent px-3 py-2.5 text-base outline-none placeholder:text-muted-foreground"
      />
      <Button type="submit" size="icon" className="size-11 rounded-xl" aria-label="Enviar" disabled={disabled || !text.trim()}>
        <ArrowUp className="size-5" aria-hidden />
      </Button>
    </form>
  )
}
