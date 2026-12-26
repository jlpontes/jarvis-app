import { Check } from 'lucide-react'
import type { Bill } from '@/api/client'
import { formatDue } from '@/lib/dates'
import { formatCents } from '@/lib/money'
import { cn } from '@/lib/utils'
import { usePlanning } from './usePlanning'

type Props = { bills: Bill[]; today: string; label: string; onOpen?: (bill: Bill) => void }

/** Contas fixas: um toque registra o pagamento. O lançamento criado aparece na lista do mês. */
export function Bills({ bills, today, label, onOpen }: Props) {
  const pay = usePlanning('/api/planejamento/pagar_conta')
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
          <li key={`${bill.id}-${bill.month}`} className="flex min-h-14 items-center gap-3 px-4 py-2">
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
                onClick={() => pay.mutate({ bill: String(bill.id), month: bill.month })}
                className="h-10 shrink-0 rounded-full border px-4 text-sm font-medium transition-colors hover:border-primary hover:text-primary disabled:opacity-50"
              >
                {verb}
              </button>
            )}
          </li>
        )
      })}
    </ul>
  )
}
