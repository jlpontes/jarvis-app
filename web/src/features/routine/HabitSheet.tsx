import { useState, type FormEvent } from 'react'
import type { Habit, Unit } from '@/api/client'
import { ConfirmButton } from '@/components/ConfirmButton'
import { FormSheet } from '@/components/FormSheet'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select } from '@/components/ui/select'
import { useSaveConfig } from './useRoutine'

type Props = { open: boolean; habit: Habit | null; onClose: () => void }

export function HabitSheet({ open, habit, onClose }: Props) {
  return (
    <FormSheet
      open={open}
      onClose={onClose}
      title={habit ? 'Editar hábito' : 'Novo hábito'}
      description="Depois, coloque o hábito nos modos em que ele faz sentido."
    >
      <HabitForm key={habit?.id ?? 'new'} habit={habit} onClose={onClose} />
    </FormSheet>
  )
}

function HabitForm({ habit, onClose }: Omit<Props, 'open'>) {
  const [name, setName] = useState(habit?.name ?? '')
  const [unit, setUnit] = useState<Unit>(habit?.unit ?? 'check')
  const [note, setNote] = useState(habit?.note ?? '')
  const [weekly, setWeekly] = useState(String(habit?.weekly_target ?? ''))
  const [remindAt, setRemindAt] = useState(habit?.remind_at ?? '')
  const [north, setNorth] = useState(habit?.north ?? false)
  const save = useSaveConfig('/api/rotina/salvar_habito', onClose)
  const archive = useSaveConfig('/api/rotina/arquivar_habito', onClose)

  const submit = (event: FormEvent) => {
    event.preventDefault()
    save.mutate({
      id: habit?.id ?? null,
      name,
      unit,
      note,
      weekly_target: weekly ? Number(weekly) : null,
      north: north && unit === 'minutes',
      remind_at: remindAt || null,
    })
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-5">
      <div className="flex flex-col gap-2">
        <Label htmlFor="habit-name">Nome</Label>
        <Input id="habit-name" value={name} maxLength={60} required onChange={(e) => setName(e.target.value)} className="h-11" />
      </div>
      <div className="grid grid-cols-2 gap-3">
        <div className="flex min-w-0 flex-col gap-2">
          <Label htmlFor="habit-unit">Medida</Label>
          <Select id="habit-unit" value={unit} onChange={(e) => setUnit(e.target.value as Unit)}>
            <option value="check">Feito ou não</option>
            <option value="minutes">Minutos</option>
            <option value="pages">Páginas</option>
          </Select>
        </div>
        <div className="flex min-w-0 flex-col gap-2">
          <Label htmlFor="habit-weekly">Frequência</Label>
          <Select id="habit-weekly" value={weekly} onChange={(e) => setWeekly(e.target.value)}>
            <option value="">Todo dia</option>
            {[1, 2, 3, 4, 5, 6].map((n) => (
              <option key={n} value={n}>
                {n}x por semana
              </option>
            ))}
          </Select>
        </div>
      </div>
      <div className="flex flex-col gap-2">
        <Label htmlFor="habit-note">Observação (opcional)</Label>
        <Input id="habit-note" value={note} maxLength={200} onChange={(e) => setNote(e.target.value)} className="h-11" />
      </div>
      <div className="flex flex-col gap-2">
        <Label htmlFor="habit-remind">Lembrar às (opcional)</Label>
        <Input
          id="habit-remind"
          type="time"
          value={remindAt}
          onChange={(e) => setRemindAt(e.target.value)}
          aria-describedby="habit-remind-help"
          className="h-11 w-36 tabular-nums"
        />
        <p id="habit-remind-help" className="text-xs text-muted-foreground">
          Um aviso no Mac, só nos dias em que ele está no plano e ainda não foi feito.
        </p>
      </div>
      {unit === 'minutes' && (
        <Label className="flex min-h-11 items-center gap-3 font-normal">
          <Checkbox checked={north} onCheckedChange={(value) => setNorth(value === true)} className="size-5" />
          Os minutos somam no Norte
        </Label>
      )}
      <div className="flex flex-col-reverse gap-2 pt-2 sm:flex-row sm:justify-between">
        {habit && (
          <ConfirmButton label="Arquivar" title={`Arquivar “${habit.name}”?`} onConfirm={() => archive.mutate({ id: habit.id })}>
            Ele sai dos modos. O histórico fica guardado e volta se você criar o hábito de novo com o mesmo nome e a mesma
            medida.
          </ConfirmButton>
        )}
        <Button type="submit" className="h-11 sm:ml-auto sm:h-10 sm:px-6" disabled={save.isPending || !name.trim()}>
          Salvar
        </Button>
      </div>
    </form>
  )
}
