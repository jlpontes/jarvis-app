import { useInfiniteQuery } from '@tanstack/react-query'
import { call, type Activity } from '@/api/client'
import { ConfirmButton } from '@/components/ConfirmButton'
import { EmptyState, ErrorState, LoadingRows } from '@/components/StatusViews'
import { Button } from '@/components/ui/button'
import { useLogoutAll } from '@/features/auth/session'
import { clockOf, formatDue, toISODate, todayISO } from '@/lib/dates'

const PAGE = 50
const SOURCES: Record<Activity['source'], string | null> = {
  screen: null, // o comum: não precisa dizer
  chat: 'pela conversa',
  terminal: 'pelo terminal',
  shortcut: 'por um atalho',
  auto: 'o Jarvis, sozinho',
}

function byDay(items: Activity[]): [string, Activity[]][] {
  const days = new Map<string, Activity[]>()
  for (const item of items) {
    const day = toISODate(new Date(item.at))
    days.set(day, [...(days.get(day) ?? []), item])
  }
  return [...days]
}

/** O que mudou, quando e por onde. Apagar a conversa não apaga isto. */
export function ActivityPage() {
  const log = useInfiniteQuery({
    queryKey: ['atividade'],
    queryFn: async ({ pageParam }) => (await call('/api/atividade/listar', { limit: PAGE, before: pageParam })).data,
    initialPageParam: null as number | null,
    getNextPageParam: (last) => (last.length === PAGE ? last[PAGE - 1].id : undefined),
    staleTime: 0,
  })
  const leave = useLogoutAll()
  const items = log.data?.pages.flat() ?? []

  return (
    <section className="flex flex-col gap-6">
      <header>
        <h1 className="text-xl font-semibold tracking-tight">Atividade</h1>
        <p className="mt-1 text-sm text-balance text-muted-foreground">Tudo o que mudou no Jarvis no último ano, e por onde o pedido chegou.</p>
      </header>

      {log.isPending && <LoadingRows />}
      {log.isError && <ErrorState message={log.error.message} onRetry={() => void log.refetch()} />}
      {log.data && items.length === 0 && <EmptyState title="Nada mudou ainda.">O que você e o Jarvis fizerem aparece aqui.</EmptyState>}
      {byDay(items).map(([day, list]) => (
        <div key={day}>
          <h2 className="mb-2 text-xs font-semibold tracking-wider text-muted-foreground uppercase">{formatDue(day, todayISO())}</h2>
          <ul className="divide-y rounded-[var(--radius)] border bg-card">
            {list.map((item) => (
              <li key={item.id} className="flex items-baseline gap-3 px-4 py-2.5 text-sm">
                <time dateTime={item.at} className="shrink-0 text-xs text-muted-foreground tabular-nums">
                  {clockOf(new Date(item.at))}
                </time>
                <span className="min-w-0">
                  <span className="block break-words">{item.summary}</span>
                  {SOURCES[item.source] && <span className="block text-xs text-muted-foreground">{SOURCES[item.source]}</span>}
                </span>
              </li>
            ))}
          </ul>
        </div>
      ))}
      {log.hasNextPage && (
        <Button variant="outline" className="h-11" disabled={log.isFetchingNextPage} onClick={() => void log.fetchNextPage()}>
          {log.isFetchingNextPage ? 'Buscando…' : 'Ver mais'}
        </Button>
      )}

      <div className="flex flex-col items-start gap-2 border-t pt-6">
        <h2 className="text-sm font-medium">Perdeu um aparelho?</h2>
        <p className="text-sm text-muted-foreground">Isto encerra o Jarvis em todos eles, inclusive neste. Depois, é só entrar de novo com a senha.</p>
        <ConfirmButton label="Sair de todos os aparelhos" title="Sair de todos os aparelhos?" onConfirm={() => leave.mutate()}>
          Você vai precisar da senha para entrar de novo, aqui também.
        </ConfirmButton>
      </div>
    </section>
  )
}
