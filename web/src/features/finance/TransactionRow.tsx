import type { Transaction } from '@/api/client'
import { formatDue } from '@/lib/dates'
import { formatCents } from '@/lib/money'
import { cn } from '@/lib/utils'

export function TransactionRow({ item, today, onOpen }: { item: Transaction; today: string; onOpen: () => void }) {
  const income = item.kind === 'income'
  return (
    <li>
      <button
        type="button"
        onClick={onOpen}
        className="flex min-h-14 w-full items-center gap-3 rounded-md px-4 py-2 text-left outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        <span className="min-w-0 flex-1">
          <span className="block text-sm break-words">{item.description}</span>
          <span className="block text-xs text-muted-foreground">
            {item.category} · {formatDue(item.date, today)}
          </span>
        </span>
        <span className={cn('shrink-0 text-sm font-medium tabular-nums', income && 'text-primary')}>
          {income ? '+' : '−'} {formatCents(item.amount_cents)}
        </span>
      </button>
    </li>
  )
}
