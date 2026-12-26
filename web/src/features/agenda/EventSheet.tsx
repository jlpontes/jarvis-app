import { useState, type FormEvent } from 'react'
import type { AgendaEvent } from '@/api/client'
import { ConfirmButton } from '@/components/ConfirmButton'
import { FormSheet } from '@/components/FormSheet'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select } from '@/components/ui/select'
import { useLinkAgenda, useRoutineConfig } from '@/features/routine/useRoutine'
import { formatFullDate, todayISO } from '@/lib/dates'
import { plain } from '@/lib/text'
import { useAgendaAction } from './useAgenda'

type Repeat = 'never' | 'weekly' | 'yearly'
type Props = { target: AgendaEvent | 'new' | null; onClose: () => void }

export function EventSheet({ target, onClose }: Props) {
  const event = target === 'new' ? null : target
  return (
    <FormSheet
      open={target !== null}
      onClose={onClose}
      title={event ? 'Editar compromisso' : 'Novo compromisso'}
      description="Com hora marcada, o Jarvis avisa 15 minutos antes."
    >
      <EventForm key={event?.key ?? 'new'} event={event} onClose={onClose} />
    </FormSheet>
  )
}

function EventForm({ event, onClose }: { event: AgendaEvent | null; onClose: () => void }) {
  const [title, setTitle] = useState(event?.title ?? '')
  const [date, setDate] = useState(event?.date ?? todayISO())
  const [start, setStart] = useState(event?.start_time ?? '')
  const [end, setEnd] = useState(event?.end_time ?? '')
  const [place, setPlace] = useState(event?.place ?? '')
  const [repeat, setRepeat] = useState<Repeat>(event?.weekly ? 'weekly' : event?.yearly ? 'yearly' : 'never')
  const weekly = repeat === 'weekly'
  const [until, setUntil] = useState(event?.until ?? '')
  const [mode, setMode] = useState<string | null>(null) // null = a pessoa não mexeu
  const config = useRoutineConfig()
  const link = useLinkAgenda()
  const modeOf = (name: string) => config.data?.links.find((l) => plain(l.name) === plain(name))?.mode_id
  const savedMode = String(modeOf(event?.title ?? title) ?? '')
  const skip = useAgendaAction('/api/agenda/pular')
  const unskip = useAgendaAction('/api/agenda/voltar')
  const miss = useAgendaAction('/api/agenda/faltar')
  const create = useAgendaAction('/api/agenda/criar')
  const edit = useAgendaAction('/api/agenda/editar')
  const remove = useAgendaAction('/api/agenda/remover')
  const busy = create.isPending || edit.isPending || remove.isPending || skip.isPending || unskip.isPending || miss.isPending

  const submit = (e: FormEvent) => {
    e.preventDefault()
    const values = {
      title,
      start_time: start || null,
      end_time: (start && end) || null,
      place: place || null,
      weekly,
      yearly: repeat === 'yearly',
      until: (weekly && until) || null,
    }
    const done = () => {
      const wanted = weekly ? (mode ?? savedMode) : savedMode
      if (wanted !== String(modeOf(title) ?? '')) link.mutate({ title, mode_id: wanted ? Number(wanted) : null })
      onClose()
    }
    if (!event?.id) create.mutate({ ...values, date }, { onSuccess: done })
    // Sem mexer no dia, ele não vai junto: numa série, isso apagaria as semanas anteriores.
    else edit.mutate({ id: event.id, ...values, ...(date !== event.date && { date }) }, { onSuccess: done })
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-5">
      <div className="flex flex-col gap-2">
        <Label htmlFor="event-title">O quê</Label>
        <Input id="event-title" value={title} maxLength={200} required onChange={(e) => setTitle(e.target.value)} className="h-11" />
      </div>
      <div className="flex flex-col gap-2">
        <Label htmlFor="event-date">Dia</Label>
        <Input id="event-date" type="date" value={date} required onChange={(e) => setDate(e.target.value)} className="h-11 tabular-nums" />
      </div>
      <div className="grid grid-cols-2 gap-3">
        <div className="flex min-w-0 flex-col gap-2">
          <Label htmlFor="event-start">Começa</Label>
          <Input id="event-start" type="time" value={start} onChange={(e) => setStart(e.target.value)} className="h-11 tabular-nums" />
        </div>
        <div className="flex min-w-0 flex-col gap-2">
          <Label htmlFor="event-end">Termina</Label>
          <Input id="event-end" type="time" value={end} disabled={!start} onChange={(e) => setEnd(e.target.value)} className="h-11 tabular-nums" />
        </div>
      </div>
      <div className="flex flex-col gap-2">
        <Label htmlFor="event-place">Lugar (opcional)</Label>
        <Input id="event-place" value={place} maxLength={200} onChange={(e) => setPlace(e.target.value)} className="h-11" />
      </div>
      <div className="flex flex-col gap-2">
        <Label htmlFor="event-repeat">Repete</Label>
        <Select id="event-repeat" value={repeat} onChange={(e) => setRepeat(e.target.value as Repeat)}>
          <option value="never">Não</option>
          <option value="weekly">Toda semana</option>
          <option value="yearly">Todo ano, como um aniversário</option>
        </Select>
      </div>
      {weekly && (
        <div className="flex flex-col gap-2">
          <Label htmlFor="event-until">Até (vazio = sem fim)</Label>
          <Input id="event-until" type="date" value={until} min={date} onChange={(e) => setUntil(e.target.value)} className="h-11 tabular-nums" />
        </div>
      )}
      {weekly && config.data && (
        <div className="flex flex-col gap-2">
          <Label htmlFor="event-mode">Modo da rotina nesses dias</Label>
          <Select id="event-mode" value={mode ?? savedMode} onChange={(e) => setMode(e.target.value)}>
            <option value="">Não muda</option>
            {config.data.modes.map((m) => (
              <option key={m.id} value={m.id}>
                {m.name}
              </option>
            ))}
          </Select>
        </div>
      )}
      {event?.id && event.weekly && (
        <Button
          type="button"
          variant="outline"
          className="h-11"
          disabled={busy}
          onClick={() => event.id && (event.skipped ? unskip : skip).mutate({ id: event.id, date: event.date }, { onSuccess: onClose })}
        >
          {event.skipped ? 'Vai ter, sim, em ' : 'Não tem em '}
          {formatFullDate(event.date)}
        </Button>
      )}
      {event?.id && event.weekly && !event.skipped && event.date <= todayISO() && (
        <Button
          type="button"
          variant="outline"
          className="h-11"
          disabled={busy}
          onClick={() => miss.mutate({ title: String(event.id), date: event.date, missed: !event.missed }, { onSuccess: onClose })}
        >
          {event.missed ? 'Fui, sim, em ' : 'Faltei em '}
          {formatFullDate(event.date)}
        </Button>
      )}
      <div className="flex flex-col-reverse gap-2 pt-2 sm:flex-row sm:justify-between">
        {event?.id && (
          <ConfirmButton
            label="Apagar"
            title={`Apagar “${event.title}”?`}
            onConfirm={() => event.id && remove.mutate({ id: event.id }, { onSuccess: onClose })}
          >
            {event.weekly && 'Ele some de todas as semanas, inclusive das passadas.'}
            {event.yearly && 'Ele some de todos os anos.'}
            {!event.weekly && !event.yearly && `Ele sai do dia ${formatFullDate(event.date)}.`}
          </ConfirmButton>
        )}
        <Button type="submit" className="h-11 sm:ml-auto sm:h-10 sm:px-6" disabled={busy || !title.trim()}>
          Salvar
        </Button>
      </div>
    </form>
  )
}
