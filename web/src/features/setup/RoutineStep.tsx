import { useState, type FormEvent } from 'react'
import type { ActionArgs } from '@/api/client'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select } from '@/components/ui/select'
import { useSetupAction } from './useSetup'

type HabitIn = ActionArgs<'/api/inicio/montar_rotina'>['habits'][number]

/** Hábitos comuns com metas pequenas. Tudo muda depois, nos Ajustes. */
const HABITS: { hint: string; habit: HabitIn }[] = [
  { hint: '1h, ou 30 min no mínimo', habit: { name: 'Academia', unit: 'minutes', target: 60, min_target: 30, weekly_target: 3, north: false, where: 'all' } },
  { hint: '30 min, no fim de semana', habit: { name: 'Cardio leve', unit: 'minutes', target: 30, min_target: 15, weekly_target: 1, north: false, where: 'weekend' } },
  { hint: '1h, no fim de semana', habit: { name: 'Esporte', unit: 'minutes', target: 60, min_target: 30, weekly_target: 1, north: false, where: 'weekend' } },
  { hint: '1h, ou 20 min no mínimo', habit: { name: 'Estudo', unit: 'minutes', target: 60, min_target: 20, weekly_target: null, north: true, where: 'all' } },
  { hint: '20 min, ou 5 no mínimo', habit: { name: 'Leitura', unit: 'minutes', target: 20, min_target: 5, weekly_target: null, north: false, where: 'all' } },
  { hint: 'um toque por dia', habit: { name: 'Suplementos', unit: 'check', target: null, min_target: null, weekly_target: null, north: false, where: 'all' } },
  { hint: 'um toque por dia', habit: { name: 'Beber água', unit: 'check', target: null, min_target: null, weekly_target: null, north: false, where: 'all' } },
  { hint: '10 min, ou 5 no mínimo', habit: { name: 'Meditação', unit: 'minutes', target: 10, min_target: 5, weekly_target: null, north: false, where: 'all' } },
]

export function RoutineStep({ onDone }: { onDone: () => void }) {
  const [clock, setClock] = useState({ wake: '', work_start: '', work_end: '', sleep: '' })
  const [chosen, setChosen] = useState<Record<string, number | null>>({}) // vezes por semana; null = todo dia
  const build = useSetupAction('/api/inicio/montar_rotina')
  const names = Object.keys(chosen)

  const toggle = (habit: HabitIn) => {
    const { [habit.name]: found, ...rest } = chosen
    setChosen(found === undefined ? { ...chosen, [habit.name]: habit.weekly_target ?? null } : rest)
  }
  const submit = (event: FormEvent) => {
    event.preventDefault()
    const habits = HABITS.filter(({ habit }) => names.includes(habit.name)).map(({ habit }) => ({ ...habit, weekly_target: chosen[habit.name] ?? null }))
    build.mutate(
      {
        wake: clock.wake || null,
        sleep: clock.sleep || null,
        work_start: clock.work_start || null,
        work_end: (clock.work_start && clock.work_end) || null,
        habits,
      },
      { onSuccess: onDone },
    )
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-5">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {(
          [
            ['wake', 'Acordo'],
            ['sleep', 'Durmo'],
            ['work_start', 'Entro no trabalho'],
            ['work_end', 'Saio do trabalho'],
          ] as const
        ).map(([key, label]) => (
          <div key={key} className="flex min-w-0 flex-col gap-2">
            <Label htmlFor={`step-${key}`}>{label}</Label>
            <Input id={`step-${key}`} type="time" value={clock[key]} onChange={(e) => setClock({ ...clock, [key]: e.target.value })} className="h-11 tabular-nums" />
          </div>
        ))}
      </div>
      <fieldset>
        <legend className="text-sm font-medium">O que você quer manter</legend>
        <ul className="mt-2 divide-y">
          {HABITS.map(({ hint, habit }) => {
            const on = names.includes(habit.name)
            return (
              <li key={habit.name} className="flex min-h-14 items-center gap-3">
                <Label className="flex min-h-11 min-w-0 flex-1 items-center gap-3 font-normal">
                  <Checkbox checked={on} onCheckedChange={() => toggle(habit)} className="size-5" />
                  <span className="min-w-0">
                    {habit.name}
                    <span className="mt-0.5 block text-xs text-muted-foreground">{hint}</span>
                  </span>
                </Label>
                {on && (
                  <Select
                    aria-label={`Quantas vezes por semana: ${habit.name}`}
                    className="w-28 shrink-0"
                    value={chosen[habit.name] ?? 7}
                    onChange={(e) => setChosen({ ...chosen, [habit.name]: Number(e.target.value) === 7 ? null : Number(e.target.value) })}
                  >
                    {(habit.where === 'weekend' ? [1, 2] : [1, 2, 3, 4, 5, 6, 7]).map((n) => (
                      <option key={n} value={n}>
                        {n === 7 ? 'todo dia' : `${n}x`}
                      </option>
                    ))}
                  </Select>
                )}
              </li>
            )
          })}
        </ul>
      </fieldset>
      <p className="text-xs text-muted-foreground">
        O Jarvis monta os cinco modos do dia: em aula, viagem ou dia caótico, vale o mínimo. O trabalho não entra no fim de semana.
      </p>
      <Button type="submit" className="h-11 self-start px-5" disabled={build.isPending || (names.length === 0 && !clock.wake && !clock.work_start && !clock.sleep)}>
        Montar a rotina
      </Button>
    </form>
  )
}
