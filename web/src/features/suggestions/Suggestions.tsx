import { Sparkles, X } from 'lucide-react'
import { useNavigate } from 'react-router'
import { Button } from '@/components/ui/button'
import { useAnswer, useSuggestions } from './useSuggestions'

/** O que o Jarvis percebeu. Uma por vez: a próxima aparece quando esta sai. */
export function Suggestions() {
  const suggestions = useSuggestions()
  const { accept, dismiss, busy } = useAnswer()
  const navigate = useNavigate()
  const [first, ...rest] = suggestions.data ?? []
  if (!first) return null

  const answer = () => {
    accept.mutate(first)
    if (first.link) void navigate(first.link)
  }

  return (
    <section aria-label="Sugestão" className="rounded-2xl border border-primary/30 bg-card p-4">
      <div className="flex items-start gap-3">
        <Sparkles className="mt-0.5 size-4 shrink-0 text-primary" aria-hidden />
        <div className="min-w-0 flex-1">
          <p className="text-sm font-medium break-words">{first.title}</p>
          <p className="mt-0.5 text-sm break-words text-muted-foreground">{first.detail}</p>
        </div>
        <Button
          variant="ghost"
          size="icon"
          className="-mt-2 -mr-2 size-11 text-muted-foreground"
          aria-label="Agora não"
          title="Agora não"
          disabled={busy}
          onClick={() => dismiss.mutate({ key: first.key, forever: false })}
        >
          <X aria-hidden />
        </Button>
      </div>
      <div className="mt-3 flex items-center gap-2 pl-7">
        <Button className="h-11 px-5" disabled={busy} onClick={answer}>
          {first.accept}
        </Button>
        <Button variant="ghost" className="h-11 px-3 text-muted-foreground" disabled={busy} onClick={() => dismiss.mutate({ key: first.key, forever: true })}>
          Não sugerir mais
        </Button>
        {rest.length > 0 && (
          <span className="ml-auto text-xs text-muted-foreground tabular-nums">
            <span aria-hidden>+{rest.length}</span>
            <span className="sr-only">mais {rest.length}</span>
          </span>
        )}
      </div>
    </section>
  )
}
