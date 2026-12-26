import { ChevronLeft, ChevronRight, Plus, RefreshCw } from 'lucide-react'
import { useState } from 'react'
import type { Agenda, AgendaEvent, Attendance } from '@/api/client'
import { EmptyState, ErrorState, LoadingRows } from '@/components/StatusViews'
import { Button } from '@/components/ui/button'
import { addDays, formatMoment, formatWeek, mondayOf, todayISO } from '@/lib/dates'
import { askedId, useLinkRequest } from '@/lib/useLinkRequest'
import { cn } from '@/lib/utils'
import { EventList } from './EventList'
import { EventSheet } from './EventSheet'
import { useAgenda, useAgendaAction, useAttendance } from './useAgenda'

export function AgendaPage() {
  const today = todayISO()
  const [monday, setMonday] = useState(mondayOf(today))
  const [target, setTarget] = useState<AgendaEvent | 'new' | null>(null)
  const [asked, setAsked] = useState<{ id: number | null; day: string } | null>(null)
  const agenda = useAgenda(monday, 7)
  useLinkRequest((params) => {
    const day = params.get('dia') ?? ''
    if (/^\d{4}-\d{2}-\d{2}$/.test(day)) {
      setMonday(mondayOf(day))
      setAsked({ id: askedId(params), day })
    }
    if (params.has('novo')) setTarget('new')
  })
  const found = asked && agenda.data?.events.find((event) => event.id !== null && event.id === asked.id && event.date === asked.day)

  return (
    <section className="flex flex-col gap-6">
      <header className="flex items-center justify-between gap-4">
        <h1 className="text-xl font-semibold tracking-tight">Agenda</h1>
        <Button className="h-11 gap-1.5 px-4" onClick={() => setTarget('new')}>
          <Plus className="size-5" aria-hidden />
          Marcar
        </Button>
      </header>
      <div className="flex items-center justify-between">
        <Button variant="ghost" size="icon" className="size-11" aria-label="Semana anterior" onClick={() => setMonday(addDays(monday, -7))}>
          <ChevronLeft aria-hidden />
        </Button>
        <h2 aria-live="polite" className="text-base font-medium">
          {formatWeek(monday)}
        </h2>
        <Button variant="ghost" size="icon" className="size-11" aria-label="Próxima semana" onClick={() => setMonday(addDays(monday, 7))}>
          <ChevronRight aria-hidden />
        </Button>
      </div>
      {agenda.isPending && <LoadingRows />}
      {agenda.isError && <ErrorState message={agenda.error.message} onRetry={() => void agenda.refetch()} />}
      {agenda.data && (
        <>
          {agenda.data.events.length + agenda.data.holidays.length === 0 ? (
            <EmptyState title="Semana livre.">Toque em Marcar, ou diga ao Jarvis: “tenho dentista quinta às 14h”.</EmptyState>
          ) : (
            <EventList events={agenda.data.events} holidays={agenda.data.holidays} today={today} onOpen={setTarget} />
          )}
          <Absences />
          <Feeds feeds={agenda.data.feeds} />
        </>
      )}
      <EventSheet
        target={target ?? found ?? null}
        onClose={() => {
          setTarget(null)
          setAsked(null)
        }}
      />
    </section>
  )
}

/** Quanto ainda dá para faltar em cada aula. Só aparece quando há aula com fim marcado ou uma falta. */
function Absences() {
  const classes = useAttendance().data ?? []
  if (classes.length === 0) return null
  return (
    <section aria-labelledby="absences">
      <h2 id="absences" className="mb-2 text-xs font-semibold tracking-wider text-muted-foreground uppercase">
        Faltas no semestre
      </h2>
      <ul className="divide-y rounded-[var(--radius)] border bg-card">
        {classes.map((item) => (
          <li key={item.title} className="flex min-h-14 items-center justify-between gap-4 px-4 py-2.5 text-sm">
            <span className="min-w-0">
              <span className="block break-words">{item.title}</span>
              <span className="block text-xs text-muted-foreground">{roomLeft(item)}</span>
            </span>
            <span className="shrink-0 font-medium tabular-nums">
              {item.missed.length}
              {item.limit !== null && ` de ${item.limit}`}
            </span>
          </li>
        ))}
      </ul>
      <p className="mt-2 text-xs text-muted-foreground">
        Em dias de aula, para 75% de presença. Confira a regra da sua faculdade. Para marcar, toque na aula do dia.
      </p>
    </section>
  )
}

function roomLeft({ missed, limit, left }: Attendance): string {
  if (limit === null) return 'Marque até quando a aula vai para saber o limite'
  if (missed.length > limit) return 'Passou do limite: vale falar com a secretaria'
  return left ? `Ainda dá para faltar ${left}` : 'O limite chegou'
}

function Feeds({ feeds }: { feeds: Agenda['feeds'] }) {
  const refresh = useAgendaAction('/api/agenda/atualizar')
  if (feeds.length === 0) {
    return (
      <p className="text-xs text-muted-foreground">
        Dá para mostrar aqui o Google Agenda ou o iCloud, só para ler: no Mac, rode <code>make agenda</code>.
      </p>
    )
  }
  return (
    <div className="flex items-center justify-between gap-3">
      <ul aria-label="Calendários assinados" className="flex flex-col gap-1 text-xs text-muted-foreground">
        {feeds.map((feed) => (
          <li key={feed.name}>
            {feed.name}: {feed.fetched_at ? `atualizado ${formatMoment(feed.fetched_at)}` : 'ainda não veio'}
            {feed.error && ` · a última busca falhou, ${feed.error}`}
          </li>
        ))}
      </ul>
      <Button
        variant="outline"
        size="icon"
        className="size-11 shrink-0"
        aria-label="Atualizar calendários"
        disabled={refresh.isPending}
        onClick={() => refresh.mutate({})}
      >
        <RefreshCw className={cn(refresh.isPending && 'animate-spin')} aria-hidden />
      </Button>
    </div>
  )
}
