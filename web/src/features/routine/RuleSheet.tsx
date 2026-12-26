import { useState, type FormEvent } from 'react'
import type { Mode, RoutineRule } from '@/api/client'
import { ConfirmButton } from '@/components/ConfirmButton'
import { FormSheet } from '@/components/FormSheet'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select } from '@/components/ui/select'
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group'
import { WEEKDAYS_FROM_MONDAY } from '@/lib/dates'
import { useSaveConfig } from './useRoutine'

type Props = { open: boolean; rule: RoutineRule | null; modes: Mode[]; onClose: () => void }

export function RuleSheet({ open, rule, modes, onClose }: Props) {
  return (
    <FormSheet
      open={open}
      onClose={onClose}
      title={rule ? 'Editar regra' : 'Nova regra'}
      description="Ex.: modo Aula às terças e quintas, só durante o semestre."
    >
      <RuleForm key={rule?.id ?? 'new'} rule={rule} modes={modes} onClose={onClose} />
    </FormSheet>
  )
}

function RuleForm({ rule, modes, onClose }: Omit<Props, 'open'>) {
  const [mode, setMode] = useState(String(rule?.mode_id ?? modes[0]?.id ?? ''))
  const [days, setDays] = useState((rule?.weekdays ?? []).map(String))
  const [label, setLabel] = useState(rule?.label ?? '')
  const [start, setStart] = useState(rule?.start_date ?? '')
  const [end, setEnd] = useState(rule?.end_date ?? '')
  const save = useSaveConfig('/api/rotina/salvar_regra', onClose)
  const remove = useSaveConfig('/api/rotina/remover_regra', onClose)

  const submit = (event: FormEvent) => {
    event.preventDefault()
    save.mutate({
      id: rule?.id ?? null,
      mode_id: Number(mode),
      label,
      weekdays: days.map(Number),
      start_date: start || null,
      end_date: end || null,
    })
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-5">
      <div className="flex flex-col gap-2">
        <Label htmlFor="rule-mode">Modo</Label>
        <Select id="rule-mode" value={mode} onChange={(e) => setMode(e.target.value)}>
          {modes.map((m) => (
            <option key={m.id} value={m.id}>
              {m.name}
            </option>
          ))}
        </Select>
      </div>
      <fieldset>
        <legend className="mb-2 text-sm font-medium">Dias da semana</legend>
        <ToggleGroup type="multiple" variant="outline" spacing={0} value={days} onValueChange={setDays} className="w-full">
          {WEEKDAYS_FROM_MONDAY.map((name, i) => (
            <ToggleGroupItem key={name} value={String(i)} className="h-11 min-w-0 flex-1 data-[state=on]:bg-accent data-[state=on]:text-accent-foreground">
              {name}
            </ToggleGroupItem>
          ))}
        </ToggleGroup>
      </fieldset>
      <div className="flex flex-col gap-2">
        <div className="grid grid-cols-2 gap-3">
          <div className="flex min-w-0 flex-col gap-2">
            <Label htmlFor="rule-start">Começo</Label>
            <Input id="rule-start" type="date" value={start} required={end !== ''} onChange={(e) => setStart(e.target.value)} className="h-11 tabular-nums" />
          </div>
          <div className="flex min-w-0 flex-col gap-2">
            <Label htmlFor="rule-end">Fim</Label>
            <Input id="rule-end" type="date" value={end} min={start} required={start !== ''} onChange={(e) => setEnd(e.target.value)} className="h-11 tabular-nums" />
          </div>
        </div>
        <p className="text-xs text-muted-foreground">Sem datas, a regra vale sempre.</p>
      </div>
      <div className="flex flex-col gap-2">
        <Label htmlFor="rule-label">Nome (opcional)</Label>
        <Input id="rule-label" value={label} maxLength={200} placeholder="Ex.: Semestre 2027.1" onChange={(e) => setLabel(e.target.value)} className="h-11" />
      </div>
      <div className="flex flex-col-reverse gap-2 pt-2 sm:flex-row sm:justify-between">
        {rule && (
          <ConfirmButton label="Apagar" title="Apagar esta regra?" onConfirm={() => remove.mutate({ id: rule.id })}>
            Os dias dela voltam para as outras regras ou para o modo padrão.
          </ConfirmButton>
        )}
        <Button type="submit" className="h-11 sm:ml-auto sm:h-10 sm:px-6" disabled={save.isPending || days.length === 0}>
          Salvar
        </Button>
      </div>
    </form>
  )
}
