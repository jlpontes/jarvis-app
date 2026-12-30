import { Check, Eye, Hourglass, TriangleAlert, Undo2, X } from 'lucide-react'
import type { ActionDone, Proposal, Turn, Working } from '@/api/client'
import { Logo } from '@/components/Logo'
import { Button } from '@/components/ui/button'
import { sentences } from '@/features/voice/spoken'
import { useSpokenSentence } from '@/features/voice/speech'
import { cn } from '@/lib/utils'
import { useDecide, useDecideAll, useStop, useUndo } from './useAssistant'

export function UserBubble({ children }: { children: string }) {
  return (
    <p className="ml-auto max-w-[85%] rounded-2xl rounded-br-md bg-accent px-4 py-2.5 text-sm break-words whitespace-pre-wrap text-accent-foreground">
      {children}
    </p>
  )
}

/** O que o Jarvis já fez nesta resposta, e o jeito de parar. Só passos que aconteceram de verdade. */
export function Thinking({ working }: { working?: Working }) {
  const stop = useStop()
  const stopping = stop.isPending || working?.stopping === true
  return (
    <div className="flex max-w-[92%] flex-col gap-2">
      {working && working.steps.length > 0 && (
        <ul aria-label="Até agora" className="flex flex-col gap-1.5">
          {working.steps.map((step, i) => {
            const Icon = step.waiting ? Hourglass : step.ok ? Check : TriangleAlert
            return (
              <li key={i} className="flex items-start gap-2 text-xs text-muted-foreground animate-in fade-in-0 motion-reduce:animate-none">
                <Icon className={cn('mt-0.5 size-3.5 shrink-0', step.ok && 'text-primary')} aria-hidden />
                <span className="min-w-0 break-words">{step.text}</span>
              </li>
            )
          })}
        </ul>
      )}
      <div className="flex min-h-11 items-center gap-2.5">
        <Logo className="size-7 animate-pulse motion-reduce:animate-none" />
        <output className="text-sm text-muted-foreground">{stopping ? 'Parando…' : 'Pensando…'}</output>
        {working && !stopping && (
          <Button variant="ghost" className="h-11 px-3 text-sm text-primary" aria-label="Parar a resposta" onClick={() => stop.mutate(working.turn_id)}>
            Parar
          </Button>
        )}
      </div>
    </div>
  )
}

/** Consultas das conversas antigas, de antes de o servidor dizer o que só consultou. */
const READ_ONLY = new Set(['listar', 'resumo', 'categorias', 'apps', 'bateria', 'dia', 'semana', 'historico', 'panorama', 'buscar', 'ver'])

export function TurnView({ turn }: { turn: Turn }) {
  // Consultas não aparecem: só o que o Jarvis de fato mudou, ou que deu errado.
  const visible = turn.actions
    .map((action, position) => ({ action, position }))
    .filter(({ action }) => !action.ok || !(action.reads || READ_ONLY.has(action.action)))
  const sources = [...new Set(turn.actions.filter(({ ok, source }) => ok && source).map(({ source }) => source))]
  return (
    <li className="flex flex-col gap-3">
      <UserBubble>{turn.user_text}</UserBubble>
      <div className="flex max-w-[92%] flex-col gap-2.5">
        <Reply turn={turn} />
        {visible.length > 0 && (
          <ul aria-label="O que foi feito" className="flex flex-col gap-1.5">
            {visible.map(({ action, position }) => (
              <Done key={position} action={action} turnId={turn.id} position={position} />
            ))}
          </ul>
        )}
        {sources.length > 0 && (
          <p className="flex items-start gap-2 text-xs text-muted-foreground">
            <Eye className="mt-0.5 size-3.5 shrink-0" aria-hidden />
            <span className="min-w-0">Olhei {new Intl.ListFormat('pt-BR').format(sources)}</span>
          </p>
        )}
        {turn.proposals.map((proposal) => (
          <ProposalCard key={proposal.id} proposal={proposal} />
        ))}
        <AnswerAll turn={turn} />
      </div>
    </li>
  )
}

/** A resposta. Enquanto é falada, a frase atual fica em destaque: voz e texto são a mesma coisa. */
function Reply({ turn }: { turn: Turn }) {
  const at = useSpokenSentence(turn.id)
  const text = turn.reply.replaceAll('**', '')
  return (
    <p className="text-sm break-words whitespace-pre-line">
      {at === null
        ? text
        : sentences(text).map((sentence, i) => (
            <span key={i} aria-current={i === at || undefined} className={cn('transition-colors motion-reduce:transition-none', i !== at && 'text-muted-foreground')}>
              {sentence}
            </span>
          ))}
    </p>
  )
}

/** Algo que o Jarvis fez sozinho. Por um dia, dá para desfazer com um toque. */
function Done({ action, turnId, position }: { action: ActionDone; turnId: number; position: number }) {
  const undo = useUndo()
  const undone = action.undo === 'done'
  return (
    <li className={cn('flex items-start gap-2 text-xs', action.ok ? 'text-muted-foreground' : 'text-destructive')}>
      {undone ? (
        <Undo2 className="mt-0.5 size-3.5 shrink-0" aria-hidden />
      ) : action.ok ? (
        <Check className="mt-0.5 size-3.5 shrink-0 text-primary" aria-hidden />
      ) : (
        <TriangleAlert className="mt-0.5 size-3.5 shrink-0" aria-hidden />
      )}
      <span className="min-w-0 break-words">
        <span className={cn(undone && 'line-through')}>{action.message}</span>
        {undone && ' Desfeito.'}
      </span>
      {action.undo === 'ready' && (
        <button
          type="button"
          disabled={undo.isPending}
          onClick={() => undo.mutate({ turn_id: turnId, position })}
          aria-label={`Desfazer: ${action.message}`}
          className="-my-3 shrink-0 rounded-md px-2 py-3 font-medium text-primary underline-offset-4 outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-50"
        >
          Desfazer
        </button>
      )}
    </li>
  )
}

const deletes = (proposal: Proposal) => proposal.action === 'remover'

/** Um toque para todos os cartões abertos. Se algum apaga, o botão diz quantos. */
function AnswerAll({ turn }: { turn: Turn }) {
  const decide = useDecideAll()
  const open = turn.proposals.filter((proposal) => proposal.status === 'pending')
  if (open.length < 2) return null
  const gone = open.filter(deletes).length
  const answer = (approve: boolean) => decide.mutate({ turn_id: turn.id, approve })
  return (
    <div className="flex gap-2">
      <Button variant={gone > 0 ? 'destructive' : 'default'} className="h-11 flex-1 gap-1.5" disabled={decide.isPending} onClick={() => answer(true)}>
        <Check aria-hidden />
        {gone === open.length ? `Apagar os ${gone}` : `Aprovar os ${open.length}${gone > 0 ? ` (${gone} para apagar)` : ''}`}
      </Button>
      <Button variant="outline" className="h-11 gap-1.5" disabled={decide.isPending} onClick={() => answer(false)}>
        <X aria-hidden />
        Recusar todos
      </Button>
    </div>
  )
}

const DECIDED: Record<Exclude<Proposal['status'], 'pending'>, string> = {
  done: 'Aprovado',
  rejected: 'Recusado. Nada mudou.',
  failed: 'Não deu certo',
  expired: 'Venceu sem resposta. Nada mudou.',
  replaced: 'Você pediu de novo. Vale o cartão mais novo.',
}

/** Uma mudança esperando o ok. Mostra o item real, não o que a IA disse sobre ele. */
function ProposalCard({ proposal }: { proposal: Proposal }) {
  const decide = useDecide()
  const pending = proposal.status === 'pending'
  const destructive = deletes(proposal)
  const answer = (approve: boolean) => decide.mutate({ proposal_id: proposal.id, approve })

  return (
    <section
      aria-label={`Pedido: ${proposal.title}`}
      className={cn('flex flex-col gap-3 panel p-4', !pending && 'opacity-70')}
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
          {/* Com `position`, o resultado já está na lista do que foi feito, com o Desfazer. */}
          {proposal.result && proposal.position === null && `: ${proposal.result}`}
        </p>
      )}
    </section>
  )
}
