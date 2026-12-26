import { Check, TriangleAlert, X } from 'lucide-react'
import type { Proposal, Turn } from '@/api/client'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { useDecide } from './useAssistant'

export function UserBubble({ children }: { children: string }) {
  return (
    <p className="ml-auto max-w-[85%] rounded-2xl rounded-br-md bg-accent px-4 py-2.5 text-sm break-words whitespace-pre-wrap text-accent-foreground">
      {children}
    </p>
  )
}

export function Thinking() {
  return (
    <output aria-label="O Jarvis está pensando" className="flex h-8 items-center gap-1.5">
      {[0, 150, 300].map((delay) => (
        <span
          key={delay}
          style={{ animationDelay: `${delay}ms` }}
          className="size-2 animate-pulse rounded-full bg-primary motion-reduce:animate-none"
        />
      ))}
    </output>
  )
}

/** Consultas não aparecem: só o que o Jarvis de fato mudou, ou que deu errado. */
const READ_ONLY = new Set(['listar', 'resumo', 'categorias', 'apps', 'bateria', 'dia', 'semana', 'historico', 'panorama', 'buscar', 'ver'])

export function TurnView({ turn }: { turn: Turn }) {
  const visible = turn.actions.filter((a) => !a.ok || !READ_ONLY.has(a.action))
  return (
    <li className="flex flex-col gap-3">
      <UserBubble>{turn.user_text}</UserBubble>
      <div className="flex max-w-[92%] flex-col gap-2.5">
        <p className="text-sm break-words whitespace-pre-line">{turn.reply.replaceAll('**', '')}</p>
        {visible.length > 0 && (
          <ul aria-label="O que foi feito" className="flex flex-col gap-1.5">
            {visible.map((action, i) => (
              <li key={i} className={cn('flex items-start gap-2 text-xs', action.ok ? 'text-muted-foreground' : 'text-destructive')}>
                {action.ok ? (
                  <Check className="mt-0.5 size-3.5 shrink-0 text-primary" aria-hidden />
                ) : (
                  <TriangleAlert className="mt-0.5 size-3.5 shrink-0" aria-hidden />
                )}
                <span className="min-w-0 break-words">{action.message}</span>
              </li>
            ))}
          </ul>
        )}
        {turn.proposals.map((proposal) => (
          <ProposalCard key={proposal.id} proposal={proposal} />
        ))}
      </div>
    </li>
  )
}

const DECIDED: Record<Exclude<Proposal['status'], 'pending'>, string> = {
  done: 'Aprovado',
  rejected: 'Recusado. Nada mudou.',
  failed: 'Não deu certo',
  expired: 'Venceu sem resposta. Nada mudou.',
}

/** Uma mudança esperando o ok. Mostra o item real, não o que a IA disse sobre ele. */
function ProposalCard({ proposal }: { proposal: Proposal }) {
  const decide = useDecide()
  const pending = proposal.status === 'pending'
  const destructive = proposal.action === 'remover'
  const answer = (approve: boolean) => decide.mutate({ proposal_id: proposal.id, approve })

  return (
    <section
      aria-label={`Pedido: ${proposal.title}`}
      className={cn('flex flex-col gap-3 rounded-[var(--radius)] border bg-card p-4', !pending && 'opacity-70')}
    >
      <div className="flex flex-col gap-1">
        <h3 className="text-sm font-semibold">{proposal.title}</h3>
        {proposal.target && <p className="text-sm break-words">{proposal.target}</p>}
        {proposal.changes.length > 0 && (
          <ul className="text-sm text-muted-foreground">
            {proposal.changes.map((change) => (
              <li key={change} className="break-words">{change}</li>
            ))}
          </ul>
        )}
      </div>
      {proposal.status === 'pending' ? (
        <div className="flex gap-2">
          <Button
            variant={destructive ? 'destructive' : 'default'}
            className="h-11 flex-1 gap-1.5"
            disabled={decide.isPending}
            onClick={() => answer(true)}
          >
            <Check aria-hidden />
            {destructive ? 'Apagar' : 'Aprovar'}
          </Button>
          <Button variant="outline" className="h-11 flex-1 gap-1.5" disabled={decide.isPending} onClick={() => answer(false)}>
            <X aria-hidden />
            Recusar
          </Button>
        </div>
      ) : (
        <p className={cn('text-xs', proposal.status === 'failed' ? 'text-destructive' : 'text-muted-foreground')}>
          {DECIDED[proposal.status]}
          {proposal.result && `: ${proposal.result}`}
        </p>
      )}
    </section>
  )
}
