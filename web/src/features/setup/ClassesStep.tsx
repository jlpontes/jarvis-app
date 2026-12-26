import { useState, type FormEvent } from 'react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select } from '@/components/ui/select'
import { useAgendaAction } from '@/features/agenda/useAgenda'
import { useLinkAgenda, useRoutineConfig } from '@/features/routine/useRoutine'
import { addDays, todayISO, weekdayOf } from '@/lib/dates'
import { plain } from '@/lib/text'

const DAYS = ['Segunda', 'Terça', 'Quarta', 'Quinta', 'Sexta', 'Sábado', 'Domingo']

/** A próxima data que cai neste dia da semana (0 = segunda), contando de `from`. */
export function nextWeekday(from: string, weekday: number): string {
  return addDays(from, (weekday - weekdayOf(from) + 7) % 7)
}

/** Uma aula por vez. O fim do semestre fica preenchido para a próxima. */
export function ClassesStep({ onSaved }: { onSaved: () => void }) {
  const [title, setTitle] = useState('')
  const [weekday, setWeekday] = useState(0)
  const [first, setFirst] = useState(todayISO())
  const [start, setStart] = useState('')
  const [end, setEnd] = useState('')
  const [until, setUntil] = useState('')
  const [added, setAdded] = useState<string[]>([])
  const config = useRoutineConfig()
  const create = useAgendaAction('/api/agenda/criar')
  const link = useLinkAgenda()

  const submit = (event: FormEvent) => {
    event.preventDefault()
    const date = nextWeekday(first, weekday)
    create.mutate(
      { title, date, start_time: start || null, end_time: (start && end) || null, weekly: true, yearly: false, until: until || null },
      {
        onSuccess: () => {
          const mode = config.data?.modes.find((m) => plain(m.name) === 'aula')
          if (mode) link.mutate({ title, mode_id: mode.id })
          setAdded([...added, `${title}, ${DAYS[weekday]?.toLowerCase()}${start && ` às ${start}`}`])
          setTitle('')
          onSaved()
        },
      },
    )
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      {added.length > 0 && (
        <ul aria-label="Aulas cadastradas agora" className="text-sm text-muted-foreground tabular-nums">
          {added.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      )}
      <div className="flex flex-col gap-2">
        <Label htmlFor="step-class">Matéria</Label>
        <Input id="step-class" value={title} maxLength={200} required onChange={(e) => setTitle(e.target.value)} className="h-11" />
      </div>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
        <div className="col-span-2 flex min-w-0 flex-col gap-2 sm:col-span-1">
          <Label htmlFor="step-weekday">Dia</Label>
          <Select id="step-weekday" value={weekday} onChange={(e) => setWeekday(Number(e.target.value))}>
            {DAYS.map((name, i) => (
              <option key={name} value={i}>
                {name}
              </option>
            ))}
          </Select>
        </div>
        <Clock id="step-start" label="Começa" value={start} onChange={setStart} />
        <Clock id="step-end" label="Termina" value={end} onChange={setEnd} />
      </div>
      <div className="grid grid-cols-2 gap-3">
        <div className="flex min-w-0 flex-col gap-2">
          <Label htmlFor="step-first">Aulas a partir de</Label>
          <Input id="step-first" type="date" required value={first} onChange={(e) => setFirst(e.target.value)} className="h-11 tabular-nums" />
        </div>
        <div className="flex min-w-0 flex-col gap-2">
          <Label htmlFor="step-until">Até</Label>
          <Input id="step-until" type="date" required min={first} value={until} onChange={(e) => setUntil(e.target.value)} className="h-11 tabular-nums" />
        </div>
      </div>
      <Button type="submit" className="h-11 self-start px-5" disabled={create.isPending || !title.trim()}>
        Salvar aula
      </Button>
    </form>
  )
}

type ClockProps = { id: string; label: string; value: string; onChange: (value: string) => void }

function Clock({ id, label, value, onChange }: ClockProps) {
  return (
    <div className="flex min-w-0 flex-col gap-2">
      <Label htmlFor={id}>{label}</Label>
      <Input id={id} type="time" value={value} onChange={(e) => onChange(e.target.value)} className="h-11 tabular-nums" />
    </div>
  )
}
