import { ChevronDown, Plus, Search } from 'lucide-react'
import { useDeferredValue, useState } from 'react'
import type { Note } from '@/api/client'
import { EmptyState, ErrorState, LoadingRows } from '@/components/StatusViews'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { formatDue, todayISO } from '@/lib/dates'
import { cn } from '@/lib/utils'
import { NoteSheet } from './NoteSheet'
import { useLibrary } from './useLearning'

export function LearningPage() {
  const [text, setText] = useState('')
  const [tag, setTag] = useState<string | null>(null)
  const [target, setTarget] = useState<Note | 'new' | null>(null)
  const library = useLibrary(useDeferredValue(text.trim()), tag)
  const data = library.data

  return (
    <section className="flex flex-col gap-6">
      <header className="flex items-center justify-between gap-4">
        <h1 className="text-xl font-semibold tracking-tight">Aprendizado</h1>
        <Button className="h-11 gap-1.5 px-4" onClick={() => setTarget('new')}>
          <Plus className="size-5" aria-hidden />
          Anotar
        </Button>
      </header>
      {library.isPending && <LoadingRows />}
      {library.isError && <ErrorState message={library.error.message} onRetry={() => void library.refetch()} />}
      {data?.total === 0 && (
        <EmptyState title="Seu diário começa aqui.">
          Toque em Anotar, ou diga ao Jarvis: “aprendi que...”. Ele traz a ideia de volta dias depois, para ela ficar.
        </EmptyState>
      )}
      {data && data.total > 0 && (
        <>
          <div className="flex flex-col gap-3">
            <div className="relative">
              <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden />
              <Input
                type="search"
                aria-label="Procurar no diário"
                placeholder="Procurar"
                value={text}
                onChange={(e) => setText(e.target.value)}
                className="h-11 pl-9"
              />
            </div>
            {data.tags.length > 0 && (
              <fieldset aria-label="Assuntos" className="-mx-4 flex min-w-0 gap-2 overflow-x-auto px-4 py-1 [scrollbar-width:none] md:mx-0 md:flex-wrap md:px-0">
                {data.tags.map((name) => (
                  <button
                    key={name}
                    type="button"
                    aria-pressed={tag === name}
                    onClick={() => setTag(tag === name ? null : name)}
                    className={cn(
                      'h-9 shrink-0 rounded-full border px-3.5 text-sm text-muted-foreground transition-colors hover:text-foreground',
                      tag === name && 'border-primary bg-primary text-primary-foreground hover:text-primary-foreground',
                    )}
                  >
                    {name}
                  </button>
                ))}
              </fieldset>
            )}
          </div>
          {data.notes.length === 0 ? (
            <EmptyState title="Nada com essas palavras." />
          ) : (
            <ul aria-label="Anotações" className="divide-y rounded-[var(--radius)] border bg-card">
              {data.notes.map((note) => (
                <NoteRow key={note.id} note={note} onEdit={() => setTarget(note)} />
              ))}
            </ul>
          )}
        </>
      )}
      <NoteSheet target={target} onClose={() => setTarget(null)} />
    </section>
  )
}

/** Fecha mostrando a ideia; abre mostrando o texto inteiro. */
function NoteRow({ note, onEdit }: { note: Note; onEdit: () => void }) {
  const details = [note.kind === 'guide' ? 'passo a passo' : null, ...note.tags, formatDue(note.date, todayISO())]
  return (
    <li>
      <details className="group">
        <summary className="flex min-h-14 cursor-pointer list-none items-center gap-3 px-4 py-3 [&::-webkit-details-marker]:hidden">
          <span className="min-w-0 flex-1">
            <span className="block text-sm font-medium break-words">{note.title}</span>
            <span className="block text-xs text-muted-foreground">{details.filter(Boolean).join(' · ')}</span>
          </span>
          <ChevronDown className="size-4 shrink-0 text-muted-foreground transition-transform group-open:rotate-180" aria-hidden />
        </summary>
        <div className="flex flex-col items-start gap-3 px-4 pb-4">
          {note.body && <p className="text-sm break-words whitespace-pre-wrap">{note.body}</p>}
          <button type="button" onClick={onEdit} className="rounded-md py-1 text-sm font-medium text-primary underline-offset-4 hover:underline">
            Editar
          </button>
        </div>
      </details>
    </li>
  )
}
