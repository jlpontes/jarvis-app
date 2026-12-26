import { ChevronRight, X } from 'lucide-react'
import { Link } from 'react-router'
import { Button } from '@/components/ui/button'
import { useSetup, useSetupAction } from './useSetup'

/** Em Hoje, enquanto faltar algum passo. */
export function SetupCard() {
  const { data } = useSetup()
  const hide = useSetupAction('/api/inicio/esconder')
  const next = data?.steps.find((step) => step.state === 'todo')
  if (!data || data.hidden || !next) return null
  const ready = data.steps.length - data.left

  return (
    <section aria-label="Primeiros passos" className="flex items-center rounded-[var(--radius)] border bg-card">
      <Link to="/comecar" className="flex min-h-14 min-w-0 flex-1 items-center gap-3 rounded-[var(--radius)] py-3 pl-4">
        <span className="min-w-0 flex-1">
          <span className="block text-sm font-medium">Deixe o Jarvis do seu jeito</span>
          <span className="block text-xs text-muted-foreground tabular-nums">
            {ready} de {data.steps.length} prontos. Agora: {next.title.toLowerCase()}
          </span>
        </span>
        <ChevronRight className="size-4 shrink-0 text-muted-foreground" aria-hidden />
      </Link>
      <Button
        variant="ghost"
        size="icon"
        className="size-11 shrink-0 text-muted-foreground"
        aria-label="Tirar os primeiros passos de Hoje"
        disabled={hide.isPending}
        onClick={() => hide.mutate({ hide: true })}
      >
        <X aria-hidden />
      </Button>
    </section>
  )
}
