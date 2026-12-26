import { useState, type FormEvent } from 'react'
import type { DayItem } from '@/api/client'
import { FormSheet } from '@/components/FormSheet'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select } from '@/components/ui/select'
import { useStartFocus } from './useFocus'

const OTHER = ''
const LENGTHS = [25, 50, 90]

type Props = { open: boolean; items: DayItem[]; suggested: number | null; onClose: () => void }

/** Escolher no quê e por quanto tempo. `suggested`: o hábito de agora. */
export function FocusSheet({ open, items, suggested, onClose }: Props) {
  return (
    <FormSheet
      open={open}
      onClose={onClose}
      title="Começar um foco"
      description="Uma coisa só, por um tempo combinado. No fim eu aviso e anoto os minutos."
    >
      {open && <FocusForm items={items} suggested={suggested} onClose={onClose} />}
    </FormSheet>
  )
}

/** O que falta para a meta de hoje, dentro do que um foco aceita. */
function missing(item: DayItem | undefined): number {
  const left = (item?.target ?? 0) - (item?.amount ?? 0)
  return left > 0 ? Math.min(Math.max(left, 5), 180) : 50
}

function FocusForm({ items, suggested, onClose }: Omit<Props, 'open'>) {
  const first = items.find((item) => item.habit_id === suggested) ?? items[0]
  const [habit, setHabit] = useState(first ? String(first.habit_id) : OTHER)
  const [title, setTitle] = useState('')
  const [typed, setTyped] = useState<string | null>(null)
  // Até a pessoa escolher, o tempo acompanha o hábito.
  const minutes = typed ?? String(missing(items.find((item) => String(item.habit_id) === habit)))
  const start = useStartFocus()

  const submit = (event: FormEvent) => {
    event.preventDefault()
    start.mutate({ habit: habit ? `#${habit}` : null, title: title.trim() || null, minutes: Number(minutes) }, { onSuccess: onClose })
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-5">
      {items.length > 0 && (
        <div className="flex flex-col gap-2">
          <Label htmlFor="focus-habit">Conta em</Label>
          <Select
            id="focus-habit"
            value={habit}
            onChange={(e) => setHabit(e.target.value)}
          >
            {items.map((item) => (
              <option key={item.habit_id} value={String(item.habit_id)}>
                {item.title}
              </option>
            ))}
            <option value={OTHER}>Nenhum hábito</option>
          </Select>
        </div>
      )}
      <div className="flex flex-col gap-2">
        <Label htmlFor="focus-title">Em quê {habit !== OTHER && <span className="font-normal text-muted-foreground">(se quiser)</span>}</Label>
        <Input
          id="focus-title"
          value={title}
          maxLength={120}
          required={habit === OTHER}
          placeholder="Lista de cálculo"
          autoComplete="off"
          onChange={(e) => setTitle(e.target.value)}
          className="h-11"
        />
      </div>
      <div className="flex flex-col gap-2">
        <Label htmlFor="focus-minutes">Minutos</Label>
        <Input
          id="focus-minutes"
          type="number"
          inputMode="numeric"
          min={5}
          max={180}
          step={1}
          required
          value={minutes}
          onChange={(e) => setTyped(e.target.value)}
          className="h-14 text-lg tabular-nums md:text-lg"
        />
        <div className="flex flex-wrap gap-2">
          {LENGTHS.map((n) => (
            <Button key={n} type="button" variant="outline" size="sm" className="h-9" onClick={() => setTyped(String(n))}>
              {n} min
            </Button>
          ))}
        </div>
      </div>
      <Button type="submit" className="h-11" disabled={start.isPending}>
        Começar
      </Button>
    </form>
  )
}
