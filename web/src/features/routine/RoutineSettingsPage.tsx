import { ChevronLeft, ChevronRight, Plus } from 'lucide-react'
import { useState, type FormEvent, type ReactNode } from 'react'
import { Link } from 'react-router'
import type { Habit, Mode, RoutineConfig, RoutineRule } from '@/api/client'
import { ErrorState, LoadingRows } from '@/components/StatusViews'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select } from '@/components/ui/select'
import { formatFullDate, WEEKDAYS_FROM_MONDAY } from '@/lib/dates'
import { HabitSheet } from './HabitSheet'
import { ModeSheet } from './ModeSheet'
import { RuleSheet } from './RuleSheet'
import { useRoutineConfig, useSaveConfig } from './useRoutine'

const UNIT_LABEL = { check: 'feito ou não', minutes: 'minutos', pages: 'páginas' } as const

export function RoutineSettingsPage() {
  const config = useRoutineConfig()
  return (
    <section className="flex flex-col gap-8">
      <header className="flex items-center gap-1">
        <Button asChild variant="ghost" size="icon" className="-ml-3 size-11">
          <Link to="/rotina" aria-label="Voltar para Rotina">
            <ChevronLeft className="size-5" aria-hidden />
          </Link>
        </Button>
        <h1 className="text-xl font-semibold tracking-tight">Ajustes da rotina</h1>
      </header>
      {config.isPending && <LoadingRows />}
      {config.isError && <ErrorState message={config.error.message} onRetry={() => void config.refetch()} />}
      {config.data && <Settings config={config.data} />}
    </section>
  )
}

type Open =
  | { kind: 'habit'; value: Habit | null }
  | { kind: 'mode'; value: Mode | null }
  | { kind: 'rule'; value: RoutineRule | null }
  | null

function Settings({ config }: { config: RoutineConfig }) {
  const [open, setOpen] = useState<Open>(null)
  const close = () => setOpen(null)
  const modeName = (id: number) => config.modes.find((m) => m.id === id)?.name ?? ''

  return (
    <>
      <NorthForm key={config.north ?? ''} saved={config.north} />

      <Group
        title="Hábitos"
        hint="O que você quer manter. A meta de cada um fica nos modos."
        add="Novo hábito"
        onAdd={() => setOpen({ kind: 'habit', value: null })}
      >
        {config.habits.map((habit) => (
          <Row
            key={habit.id}
            title={habit.name}
            detail={[
              UNIT_LABEL[habit.unit],
              habit.weekly_target && `${habit.weekly_target}x por semana`,
              habit.north && 'soma no Norte',
              habit.remind_at && `lembra às ${habit.remind_at}`,
              habit.note,
            ]}
            onOpen={() => setOpen({ kind: 'habit', value: habit })}
          />
        ))}
      </Group>

      <Group
        title="Modos do dia"
        hint="Cada modo tem os próprios horários, metas e mínimos."
        add="Novo modo"
        onAdd={() => setOpen({ kind: 'mode', value: null })}
      >
        {config.modes.map((mode) => (
          <Row
            key={mode.id}
            title={mode.name}
            detail={[mode.is_default && 'padrão', mode.items.map((i) => i.title).join(', ') || 'vazio']}
            onOpen={() => setOpen({ kind: 'mode', value: mode })}
          />
        ))}
      </Group>

      <Group
        title="Semana e semestre"
        hint="Quando um modo vale sozinho. Um período, como o semestre, ganha da semana comum."
        add="Nova regra"
        onAdd={() => setOpen({ kind: 'rule', value: null })}
      >
        {config.rules.map((rule) => (
          <Row
            key={rule.id}
            title={`${modeName(rule.mode_id)}: ${rule.weekdays.map((d) => WEEKDAYS_FROM_MONDAY[d]).join(', ')}`}
            detail={[
              rule.label,
              rule.start_date && rule.end_date
                ? `${formatFullDate(rule.start_date)} a ${formatFullDate(rule.end_date)}`
                : 'sempre',
            ]}
            onOpen={() => setOpen({ kind: 'rule', value: rule })}
          />
        ))}
      </Group>

      <FromAgenda config={config} modeName={modeName} />

      <HabitSheet open={open?.kind === 'habit'} habit={open?.kind === 'habit' ? open.value : null} onClose={close} />
      <ModeSheet
        open={open?.kind === 'mode'}
        mode={open?.kind === 'mode' ? open.value : null}
        habits={config.habits}
        onClose={close}
      />
      <RuleSheet
        open={open?.kind === 'rule'}
        rule={open?.kind === 'rule' ? open.value : null}
        modes={config.modes}
        onClose={close}
      />
    </>
  )
}

/** O modo que muda sozinho pela agenda: feriados e compromissos ligados a um modo. */
function FromAgenda({ config, modeName }: { config: RoutineConfig; modeName: (id: number) => string }) {
  const holiday = useSaveConfig('/api/rotina/modo_feriado')
  const link = useSaveConfig('/api/rotina/ligar_agenda')
  return (
    <div className="flex flex-col gap-3">
      <div>
        <h2 className="text-base font-semibold">Pela agenda</h2>
        <p className="text-sm text-muted-foreground">
          O dia muda de modo sozinho. O modo que você escolhe à mão continua valendo mais.
        </p>
      </div>
      <div className="flex flex-col gap-2">
        <Label htmlFor="holiday-mode">Nos feriados nacionais</Label>
        <Select
          id="holiday-mode"
          value={String(config.holiday_mode_id ?? '')}
          disabled={holiday.isPending}
          onChange={(e) => holiday.mutate({ mode_id: e.target.value ? Number(e.target.value) : null })}
        >
          <option value="">Não muda</option>
          {config.modes.map((mode) => (
            <option key={mode.id} value={mode.id}>
              {mode.name}
            </option>
          ))}
        </Select>
      </div>
      {config.links.length > 0 && (
        <ul aria-label="Compromissos que mudam o modo" className="divide-y rounded-[var(--radius)] border bg-card">
          {config.links.map((item) => (
            <li key={item.name} className="flex min-h-14 items-center gap-3 py-1 pr-1 pl-4">
              <span className="min-w-0 flex-1 text-sm break-words">
                {item.name}: modo {modeName(item.mode_id)}
              </span>
              <Button
                variant="ghost"
                className="h-11 px-3 text-muted-foreground"
                aria-label={`Parar de mudar o modo por “${item.name}”`}
                disabled={link.isPending}
                onClick={() => link.mutate({ title: item.name, mode_id: null })}
              >
                Parar
              </Button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function NorthForm({ saved }: { saved: string | null }) {
  const [text, setText] = useState(saved ?? '')
  const save = useSaveConfig('/api/rotina/norte')
  const submit = (event: FormEvent) => {
    event.preventDefault()
    save.mutate({ text })
  }
  return (
    <form onSubmit={submit} className="flex flex-col gap-2">
      <label htmlFor="north" className="text-base font-semibold">
        Norte
      </label>
      <p className="text-sm text-muted-foreground">A meta que dá sentido ao resto. Ela aparece no Hoje, com as horas investidas.</p>
      <div className="flex gap-2">
        <Input
          id="north"
          value={text}
          maxLength={200}
          placeholder="Para onde você está indo?"
          onChange={(e) => setText(e.target.value)}
          className="h-11 flex-1"
        />
        <Button type="submit" className="h-11 px-4" disabled={save.isPending || text.trim() === (saved ?? '')}>
          Salvar
        </Button>
      </div>
    </form>
  )
}

type GroupProps = { title: string; hint: string; add: string; onAdd: () => void; children: ReactNode[] }

function Group({ title, hint, add, onAdd, children }: GroupProps) {
  return (
    <div className="flex flex-col gap-3">
      <div>
        <h2 className="text-base font-semibold">{title}</h2>
        <p className="text-sm text-muted-foreground">{hint}</p>
      </div>
      {children.length > 0 && <ul className="divide-y rounded-[var(--radius)] border bg-card">{children}</ul>}
      <Button variant="outline" className="h-11 self-start px-4" onClick={onAdd}>
        <Plus aria-hidden />
        {add}
      </Button>
    </div>
  )
}

type RowProps = { title: string; detail: (string | number | false | null)[]; onOpen: () => void }

function Row({ title, detail, onOpen }: RowProps) {
  return (
    <li>
      <button
        type="button"
        onClick={onOpen}
        className="flex min-h-14 w-full items-center gap-3 rounded-md px-4 py-2 text-left outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        <span className="min-w-0 flex-1">
          <span className="block text-sm break-words">{title}</span>
          <span className="block truncate text-xs text-muted-foreground">{detail.filter(Boolean).join(' · ')}</span>
        </span>
        <ChevronRight className="size-4 shrink-0 text-muted-foreground" aria-hidden />
      </button>
    </li>
  )
}
