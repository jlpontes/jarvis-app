import { Check } from 'lucide-react'
import { useState } from 'react'
import type { Bill } from '@/api/client'
import { Button } from '@/components/ui/button'
import { formatDue } from '@/lib/dates'
import { formatCents } from '@/lib/money'
import { cn } from '@/lib/utils'
import { usePlanning } from './usePlanning'

type Props = { bills: Bill[]; today: string; label: string; onOpen?: (bill: Bill) => void }

/** Contas fixas: um toque registra o pagamento. O lançamento criado aparece na lista do mês. */
export function Bills({ bills, today, label, onOpen }: Props) {
  const pay = usePlanning('/api/planejamento/pagar_conta')
  const link = usePlanning('/api/planejamento/ligar_pagamento')
  const [asking, setAsking] = useState<number | null>(null) // "não é este que você já lançou?"
  return (
    <ul aria-label={label} className="divide-y rounded-[var(--radius)] border bg-card">
      {bills.map((bill) => {
        const paid = bill.paid_cents !== null
        const verb = bill.kind === 'income' ? 'Recebi' : 'Paguei'
        const text = (
          <>
            <span className={cn('block text-sm break-words', paid && 'text-muted-foreground')}>{bill.name}</span>
            <span className="block text-xs text-muted-foreground tabular-nums">
              {formatCents(bill.paid_cents ?? bill.amount_cents)} · {formatDue(bill.due_date, today)}
            </span>
          </>
        )
        return (
          <li key={`${bill.id}-${bill.month}`} className="px-4 py-2">
            <div className="flex min-h-10 items-center gap-3">
              {onOpen ? (
                <button type="button" aria-label={`Editar ${bill.name}`} onClick={() => onOpen(bill)} className="min-w-0 flex-1 rounded-md py-1 text-left">
                  {text}
                </button>
              ) : (
                <span className="min-w-0 flex-1">{text}</span>
              )}
              {!paid && bill.on_card ? (
                <span className="text-sm text-muted-foreground">No cartão</span>
              ) : paid ? (
                <span className="flex items-center gap-1.5 text-sm text-primary">
                  <Check className="size-4" aria-hidden />
                  {bill.kind === 'income' ? 'Recebida' : 'Paga'}
                </span>
              ) : (
                <button
                  type="button"
                  aria-label={`${verb} ${bill.name}`}
                  disabled={pay.isPending}
                  onClick={() => (bill.lookalike ? setAsking(bill.id) : pay.mutate({ bill: String(bill.id), month: bill.month }))}
                  className="h-11 shrink-0 rounded-full border px-4 text-sm font-medium transition-colors hover:border-primary hover:text-primary disabled:opacity-50"
                >
                  {verb}
                </button>
              )}
            </div>
            {!paid && bill.lookalike && asking === bill.id && (
              <div className="pb-1">
                <p className="text-sm text-muted-foreground">
                  Você já lançou “{bill.lookalike.description}” com esse valor. É esta conta?
                </p>
                <div className="mt-2 flex flex-wrap gap-2">
                  <Button
                    className="h-11 px-5"
                    disabled={link.isPending}
                    onClick={() => link.mutate({ bill: String(bill.id), transaction_id: bill.lookalike?.id ?? 0 })}
                  >
                    É essa
                  </Button>
                  <Button variant="ghost" className="h-11 px-4" disabled={pay.isPending} onClick={() => pay.mutate({ bill: String(bill.id), month: bill.month })}>
                    Não, lançar outra
                  </Button>
                </div>
              </div>
            )}
          </li>
        )
      })}
    </ul>
  )
}
