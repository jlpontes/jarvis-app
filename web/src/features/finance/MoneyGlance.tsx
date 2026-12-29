import { ErrorState, LoadingRows } from '@/components/StatusViews'
import { formatMonth, todayISO } from '@/lib/dates'
import { formatCents } from '@/lib/money'
import { Bills } from './Bills'
import { useOutlook } from './OutlookCard'
import { useMonthSummary } from './useFinance'
import { useOpenBills } from './usePlanning'

const SHOWN = 2

/** O dinheiro em uma olhada: o que já saiu, o que falta pagar e, à parte, o que deve sobrar. */
export function MoneyGlance() {
  const today = todayISO()
  const month = today.slice(0, 7)
  const summary = useMonthSummary(month)
  const bills = useOpenBills()
  const outlook = useOutlook(null)
  const failed = [summary, bills, outlook].find((query) => query.isError)
  const now = outlook.data?.income_known ? outlook.data.months[0] : null
  const open = bills.data ?? []

  if (failed?.error) {
    return (
      <ErrorState
        message={failed.error.message}
        onRetry={() => {
          for (const query of [summary, bills, outlook]) if (query.isError) void query.refetch()
        }}
      />
    )
  }
  if (summary.isPending) return <LoadingRows rows={2} />
  return (
    <div className="flex flex-col gap-3">
      <dl className="panel p-4">
        <dt className="text-sm text-muted-foreground">Gastos em {formatMonth(month).split(' ')[0]}, até agora</dt>
        <dd className="text-xl font-semibold tracking-tight tabular-nums">{formatCents(summary.data?.expense_cents ?? 0)}</dd>
      </dl>
      {open.length > 0 && <Bills bills={open.slice(0, SHOWN)} today={today} label="Contas a pagar" />}
      {open.length > SHOWN && (
        <p className="px-1 text-xs text-muted-foreground">
          Mais {open.length - SHOWN} {open.length - SHOWN === 1 ? 'conta' : 'contas'} em Dinheiro.
        </p>
      )}
      {now && (
        <dl className="forecast p-4">
          <dt className="text-sm text-muted-foreground">Previsto: {now.left_cents >= 0 ? 'deve sobrar' : 'deve faltar'} neste mês</dt>
          <dd className="text-lg font-medium text-muted-foreground tabular-nums">{formatCents(Math.abs(now.left_cents))}</dd>
        </dl>
      )}
    </div>
  )
}
