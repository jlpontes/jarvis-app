import { Plus, X } from 'lucide-react'
import { useId, useRef, useState, type FormEvent } from 'react'
import type { Habit, Mode, ModeItem } from '@/api/client'
import { ConfirmButton } from '@/components/ConfirmButton'
import { FormSheet } from '@/components/FormSheet'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select } from '@/components/ui/select'
import { useSaveConfig } from './useRoutine'

type Props = { open: boolean; mode: Mode | null; habits: Habit[]; onClose: () => void }

export function ModeSheet({ open, mode, habits, onClose }: Props) {
  return (
    <FormSheet
      open={open}
      onClose={onClose}
      title={mode ? `Modo ${mode.name}` : 'Novo modo'}
      description="Mudar um modo vale de hoje em diante. O passado não muda."
    >
      <ModeForm key={mode?.id ?? 'new'} mode={mode} habits={habits} onClose={onClose} />
    </FormSheet>
  )
}

/** Uma linha do formulário: tudo texto, como nos campos. `habit` vazio = compromisso. */
type Draft = { key: number; habit: string; title: string; note: string; start: string; end: string; target: string; min: string }

const text = (value: string | number | null) => (value === null ? '' : String(value))
const number = (value: string) => (value ? Number(value) : null)

function toDraft(item: ModeItem, key: number): Draft {
  return {
    key,
    habit: text(item.habit_id),
    title: item.habit_id === null ? item.title : '',
    note: text(item.note),
    start: text(item.start_time),
    end: text(item.end_time),
    target: text(item.target),
    min: text(item.min_target),
  }
}

function ModeForm({ mode, habits, onClose }: Omit<Props, 'open'>) {
  const [name, setName] = useState(mode?.name ?? '')
  const [items, setItems] = useState(() => (mode?.items ?? []).map(toDraft))
  const nextKey = useRef(items.length)
  const save = useSaveConfig('/api/rotina/salvar_modo', onClose)
  const remove = useSaveConfig('/api/rotina/remover_modo', onClose)

  const add = (habit: string) => {
    nextKey.current += 1
    setItems([...items, { key: nextKey.current, habit, title: '', note: '', start: '', end: '', target: '', min: '' }])
  }
  const change = (key: number, part: Partial<Draft>) =>
    setItems(items.map((item) => (item.key === key ? { ...item, ...part } : item)))
  const unused = habits.filter((h) => items.every((item) => item.habit !== String(h.id)))

  const submit = (event: FormEvent) => {
    event.preventDefault()
    save.mutate({
      id: mode?.id ?? null,
      name,
      items: items.map((item) => ({
        habit_id: number(item.habit),
        title: item.habit ? null : item.title,
        note: item.note,
        start_time: item.start || null,
        end_time: item.end || null,
        target: number(item.target),
        min_target: number(item.min),
      })),
    })
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-5">
      <div className="flex flex-col gap-2">
        <Label htmlFor="mode-name">Nome</Label>
        <Input id="mode-name" value={name} maxLength={60} required onChange={(e) => setName(e.target.value)} className="h-11" />
      </div>
      {items.map((item) => (
        <ItemFields
          key={item.key}
          item={item}
          habit={habits.find((h) => String(h.id) === item.habit)}
          onChange={(part) => change(item.key, part)}
          onRemove={() => setItems(items.filter((i) => i.key !== item.key))}
        />
      ))}
      <div className="flex flex-col gap-2 sm:flex-row">
        {unused.length > 0 && (
          <div className="flex-1">
            <Select aria-label="Adicionar hábito" value="" onChange={(e) => e.target.value && add(e.target.value)}>
              <option value="">Adicionar hábito…</option>
              {unused.map((h) => (
                <option key={h.id} value={h.id}>
                  {h.name}
                </option>
              ))}
            </Select>
          </div>
        )}
        <Button type="button" variant="outline" className="h-11" onClick={() => add('')}>
          <Plus aria-hidden />
          Compromisso
        </Button>
      </div>
      <div className="flex flex-col-reverse gap-2 pt-2 sm:flex-row sm:justify-between">
        {mode && !mode.is_default && (
          <ConfirmButton label="Apagar modo" title={`Apagar o modo “${mode.name}”?`} onConfirm={() => remove.mutate({ id: mode.id })}>
            As regras e os dias marcados com ele voltam ao automático. O que você registrou continua guardado.
          </ConfirmButton>
        )}
        <Button type="submit" className="h-11 sm:ml-auto sm:h-10 sm:px-6" disabled={save.isPending || !name.trim()}>
          Salvar
        </Button>
      </div>
    </form>
  )
}

type ItemProps = { item: Draft; habit: Habit | undefined; onChange: (part: Partial<Draft>) => void; onRemove: () => void }

function ItemFields({ item, habit, onChange, onRemove }: ItemProps) {
  const id = useId()
  const measured = habit !== undefined && habit.unit !== 'check'
  const label = habit?.name ?? (item.title || 'Compromisso')
  const unit = habit?.unit === 'pages' ? 'páginas' : 'min'

  return (
    <fieldset className="flex flex-col gap-3 rounded-xl border bg-card p-4">
      <legend className="sr-only">{label}</legend>
      <div className="flex items-center gap-2">
        {habit ? (
          <p className="min-w-0 flex-1 text-sm font-medium break-words">{habit.name}</p>
        ) : (
          <Input
            aria-label="Título do compromisso"
            placeholder="Ex.: Trabalho"
            value={item.title}
            maxLength={60}
            required
            onChange={(e) => onChange({ title: e.target.value })}
            className="h-11 flex-1"
          />
        )}
        <Button type="button" variant="ghost" size="icon" className="-mr-2 size-11" aria-label={`Tirar “${label}” do modo`} onClick={onRemove}>
          <X aria-hidden />
        </Button>
      </div>
      <div className="grid grid-cols-2 gap-3">
        <Field id={`${id}-start`} label="Começa" type="time" value={item.start} onChange={(start) => onChange({ start })} />
        <Field id={`${id}-end`} label="Termina" type="time" value={item.end} onChange={(end) => onChange({ end })} />
        {measured && (
          <>
            <Field id={`${id}-target`} label={`Meta (${unit})`} type="number" required value={item.target} onChange={(target) => onChange({ target })} />
            <Field id={`${id}-min`} label={`Mínimo (${unit})`} type="number" value={item.min} onChange={(min) => onChange({ min })} />
          </>
        )}
      </div>
      <Field id={`${id}-note`} label="Observação" type="text" value={item.note} onChange={(note) => onChange({ note })} />
    </fieldset>
  )
}

type FieldProps = { id: string; label: string; type: string; value: string; required?: boolean; onChange: (value: string) => void }

function Field({ id, label, type, value, required = false, onChange }: FieldProps) {
  return (
    <div className="flex min-w-0 flex-col gap-1.5">
      <Label htmlFor={id} className="text-xs text-muted-foreground">
        {label}
      </Label>
      <Input
        id={id}
        type={type}
        value={value}
        required={required}
        {...(type === 'number' ? { min: 1, max: 1440, inputMode: 'numeric' as const } : { maxLength: 200 })}
        onChange={(e) => onChange(e.target.value)}
        className="h-11 tabular-nums"
      />
    </div>
  )
}
