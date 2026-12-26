import { useState, type FormEvent } from 'react'
import type { AgendaEvent } from '@/api/client'
import { ConfirmButton } from '@/components/ConfirmButton'
import { FormSheet } from '@/components/FormSheet'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { formatFullDate, todayISO } from '@/lib/dates'
import { useAgendaAction } from './useAgenda'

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
  const [weekly, setWeekly] = useState(event?.weekly ?? false)
  const [until, setUntil] = useState(event?.until ?? '')
  const create = useAgendaAction('/api/agenda/criar')
  const edit = useAgendaAction('/api/agenda/editar')
  const remove = useAgendaAction('/api/agenda/remover')
  const busy = create.isPending || edit.isPending || remove.isPending

  const submit = (e: FormEvent) => {
    e.preventDefault()
    const values = {
      title,
      start_time: start || null,
      end_time: (start && end) || null,
      place: place || null,
      weekly,
      until: (weekly && until) || null,
    }
    if (!event?.id) create.mutate({ ...values, date }, { onSuccess: onClose })
    // Sem mexer no dia, ele não vai junto: numa série, isso apagaria as semanas anteriores.
    else edit.mutate({ id: event.id, ...values, ...(date !== event.date && { date }) }, { onSuccess: onClose })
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
      <Label className="flex min-h-11 items-center gap-3 font-normal">
        <Checkbox checked={weekly} onCheckedChange={(value) => setWeekly(value === true)} className="size-5" />
        Repete toda semana
      </Label>
      {weekly && (
        <div className="flex flex-col gap-2">
          <Label htmlFor="event-until">Até (vazio = sem fim)</Label>
          <Input id="event-until" type="date" value={until} min={date} onChange={(e) => setUntil(e.target.value)} className="h-11 tabular-nums" />
        </div>
      )}
      <div className="flex flex-col-reverse gap-2 pt-2 sm:flex-row sm:justify-between">
        {event?.id && (
          <ConfirmButton
            label="Apagar"
            title={`Apagar “${event.title}”?`}
            onConfirm={() => event.id && remove.mutate({ id: event.id }, { onSuccess: onClose })}
          >
            {event.weekly ? 'Ele some de todas as semanas, inclusive das passadas.' : `Ele sai do dia ${formatFullDate(event.date)}.`}
          </ConfirmButton>
        )}
        <Button type="submit" className="h-11 sm:ml-auto sm:h-10 sm:px-6" disabled={busy || !title.trim()}>
          Salvar
        </Button>
      </div>
    </form>
  )
}
