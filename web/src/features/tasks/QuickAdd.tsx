import { useQuery, useQueryClient } from '@tanstack/react-query'
import { CalendarClock, Plus, X } from 'lucide-react'
import { useEffect, useState, type FormEvent, type KeyboardEvent, type RefObject } from 'react'
import { Button } from '@/components/ui/button'
import { formatDue, todayISO } from '@/lib/dates'
import { useFocusShortcut } from '@/lib/useFocusShortcut'
import { understandOptions, useAddTask } from './useTasks'

type Props = {
  inputRef: RefObject<HTMLInputElement | null>
  /** O dia de uma frase sem dia. */
  day?: string
  /** `/` foca esta caixa. */
  shortcut?: boolean
}

/** O texto, um instante depois de a pessoa parar de digitar. */
function useSettled(text: string): string {
  const [settled, setSettled] = useState(text)
  useEffect(() => {
    const timer = setTimeout(() => setSettled(text), 200)
    return () => clearTimeout(timer)
  }, [text])
  return settled
}

/** Caixa de captura: "pagar o boleto sexta às 10h". `/` foca, Enter envia, Esc limpa. */
export function QuickAdd({ inputRef, day, shortcut = true }: Props) {
  const [text, setText] = useState('')
  const [literal, setLiteral] = useState(false) // a pessoa dispensou a data entendida
  const queryClient = useQueryClient()
  const add = useAddTask()
  const clean = text.trim()
  const settled = useSettled(clean)
  const understood = useQuery({ ...understandOptions(settled), enabled: settled !== '' && !literal })
  const found = clean !== '' && settled === clean && !literal ? understood.data : undefined

  const asWritten = `Deixar ${day ? 'para hoje' : 'sem data'}, do jeito que escrevi`

  useFocusShortcut(inputRef, shortcut)

  const reset = () => {
    setText('')
    setLiteral(false)
  }

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    if (!clean) return
    reset()
    // Enter antes de a ficha aparecer também vale. Se não der para entender, vai como está.
    const parts = literal ? null : await queryClient.fetchQuery(understandOptions(clean)).catch(() => null)
    const task = parts ?? { title: clean }
    add.mutate(
      { ...task, due_date: parts?.due_date ?? day, priority: 'medium' },
      // Se falhar e a pessoa não digitou outra coisa, o texto volta para a caixa.
      { onError: () => setText((current) => current || clean) },
    )
  }

  const onKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === 'Escape') {
      reset()
      if (!text) inputRef.current?.blur()
    }
  }

  return (
    <form onSubmit={(event) => void submit(event)} className="flex flex-col gap-2">
      <div className="flex gap-2">
        <label htmlFor="quick-add" className="sr-only">
          Nova tarefa
        </label>
        <input
          ref={inputRef}
          id="quick-add"
          value={text}
          onChange={(e) => {
            setText(e.target.value)
            if (!e.target.value) setLiteral(false) // frase nova, começa do zero
          }}
          onKeyDown={onKeyDown}
          placeholder="Pagar o boleto sexta às 10h"
          autoComplete="off"
          enterKeyHint="done"
          maxLength={500}
          className="h-12 min-w-0 flex-1 rounded-[var(--radius)] border border-input bg-card px-4 text-base shadow-xs outline-none transition-colors placeholder:text-muted-foreground focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/30"
        />
        <Button type="submit" className="h-12 gap-1.5 px-4" disabled={!clean}>
          <Plus className="size-5" aria-hidden />
          <span className="sr-only sm:not-sr-only">Adicionar</span>
        </Button>
      </div>
      {found?.due_date && (
        <output className="flex min-h-11 items-center gap-2 pl-1 text-sm">
          <CalendarClock className="size-4 shrink-0 text-primary" aria-hidden />
          <span className="min-w-0 truncate">
            {/* O dia primeiro: em tela estreita, o que se corta é o título. */}
            <span className="text-primary">
              {formatDue(found.due_date, todayISO(), found.due_time)}
              {found.repeat && `, ${found.repeat}`}
            </span>
            {' · '}
            {found.title}
          </span>
          <Button
            type="button"
            variant="ghost"
            size="icon"
            className="size-11 shrink-0 text-muted-foreground"
            aria-label={asWritten}
            title={asWritten}
            onClick={() => {
              setLiteral(true)
              inputRef.current?.focus()
            }}
          >
            <X aria-hidden />
          </Button>
        </output>
      )}
    </form>
  )
}
