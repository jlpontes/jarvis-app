import { Plus } from 'lucide-react'
import { useState, type FormEvent, type KeyboardEvent, type RefObject } from 'react'
import { Button } from '@/components/ui/button'
import { useFocusShortcut } from '@/lib/useFocusShortcut'
import { useAddTask } from './useTasks'

type Props = { inputRef: RefObject<HTMLInputElement | null> }

/** Caixa de captura. `/` foca, Enter envia, Esc limpa. */
export function QuickAdd({ inputRef }: Props) {
  const [title, setTitle] = useState('')
  const add = useAddTask()

  useFocusShortcut(inputRef)

  const submit = (event: FormEvent) => {
    event.preventDefault()
    const clean = title.trim()
    if (!clean) return
    add.mutate({ title: clean, priority: 'medium' })
    setTitle('')
  }

  const onKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === 'Escape') {
      setTitle('')
      if (!title) inputRef.current?.blur()
    }
  }

  return (
    <form onSubmit={submit} className="flex gap-2">
      <label htmlFor="quick-add" className="sr-only">
        Nova tarefa
      </label>
      <input
        ref={inputRef}
        id="quick-add"
        value={title}
        onChange={(e) => setTitle(e.target.value)}
        onKeyDown={onKeyDown}
        placeholder="Nova tarefa…"
        autoComplete="off"
        enterKeyHint="done"
        maxLength={500}
        className="h-12 min-w-0 flex-1 rounded-[var(--radius)] border border-input bg-card px-4 text-base shadow-xs outline-none transition-colors placeholder:text-muted-foreground focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/30"
      />
      <Button type="submit" className="h-12 gap-1.5 px-4" disabled={!title.trim()}>
        <Plus className="size-5" aria-hidden />
        <span className="sr-only sm:not-sr-only">Adicionar</span>
      </Button>
    </form>
  )
}
