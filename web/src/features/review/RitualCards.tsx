import { ArrowRight, Check, ChevronDown, Compass, Moon } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import type { DayItem } from '@/api/client'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { formatAmount, isKept } from '@/features/routine/day'
import { useDay } from '@/features/routine/useRoutine'
import { formatDue, formatWeek, todayISO } from '@/lib/dates'
import { cn } from '@/lib/utils'
import { useDayClosed } from './useDayClosed'
import { useCloseDay, useRituals } from './useReview'

/** A partir desta hora, Hoje oferece fechar o dia. De madrugada o dia já é outro. */
const EVENING = 18
/** Até esta hora ele fica recolhido: a noite ainda tem hábitos pela frente. */
const LATE = 21

/** Os rituais na hora deles: a revisão no domingo, a linha do dia à noite. Fora disso, nada. */
export function RitualCards({ hour }: { hour: number }) {
  const today = todayISO()
  const rituals = useRituals(today)
  // O que a pessoa começou a escrever segura o cartão como estava, mesmo que o dia vire no meio.
  const [draft, setDraft] = useState<Closing | null>(null)
  if (!rituals.data && !draft) return null
  const { note = null, focus = null, review_week = null, usual = [] } = rituals.data ?? {}
  const closing = draft ?? { day: today, saved: note, usual }
  return (
    <>
      {review_week && (
        <Link
          to={`/revisao?semana=${review_week}`}
          className="flex items-center gap-4 rounded-2xl border border-primary/30 bg-accent p-5 text-accent-foreground transition-colors hover:border-primary/60"
        >
          <Compass className="size-6 shrink-0" aria-hidden />
          <span className="min-w-0 flex-1">
            <span className="block font-semibold">Revisão da semana</span>
            <span className="block text-sm opacity-80">{formatWeek(review_week)} · uns 20 minutos</span>
          </span>
          <ArrowRight className="size-5 shrink-0" aria-hidden />
        </Link>
      )}
      {focus && (
        <p className="text-sm">
          <span className="text-muted-foreground">Tema da semana: </span>
          <span className="font-medium break-words">{focus}</span>
        </p>
      )}
      {(hour >= EVENING || draft) && (
        <CloseDay
          key={`${closing.day}:${closing.saved ?? ''}`}
          {...closing}
          today={today}
          latest={closing.day === today ? note : closing.saved}
          late={hour >= LATE || draft !== null}
          onDraft={(started) => setDraft(started ? closing : null)}
        />
      )}
    </>
  )
}

type Closing = { day: string; saved: string | null; usual: number[] }
type CloseDayProps = Closing & { today: string; latest: string | null; late: boolean; onDraft: (started: boolean) => void }

/** Tudo de uma vez: os hábitos em aberto como fichas e uma linha sobre o dia. */
function CloseDay({ day, saved, usual, today, latest, late, onDraft }: CloseDayProps) {
  const plan = useDay(day)
  const open = (plan.data?.items ?? []).filter((item) => item.habit_id !== null && item.target && !isKept(item) && !item.optional)
  // Só o que a pessoa quase sempre faz já vem marcado, e ela vê antes de confirmar.
  const [touched, setTouched] = useState<Record<number, boolean>>({})
  const marked = (item: DayItem) => touched[item.habit_id ?? 0] ?? usual.includes(item.habit_id ?? 0)
  const [text, setText] = useState(saved ?? '')
  const [editing, setEditing] = useState(false)
  const [closed, setClosed] = useDayClosed(day)
  const [opened, setOpened] = useState(false)
  const close = useCloseDay(
    () => {
      setEditing(false)
      setClosed(true)
      onDraft(false)
    },
    () => setClosed(false),
  )

  if (closed && !saved && !editing) {
    return (
      <section aria-label="Diário de hoje" className="flex items-center gap-3 rounded-2xl border bg-card p-4 text-sm">
        <Moon className="size-4 shrink-0 text-primary" aria-hidden />
        <p className="flex-1">Dia fechado. Bom descanso.</p>
        <button
          type="button"
          className="-my-2 shrink-0 rounded-md py-2 font-medium text-primary underline-offset-4 hover:underline"
          onClick={() => setEditing(true)}
        >
          Escrever algo
        </button>
      </section>
    )
  }
  if (saved && !editing) {
    return (
      <section aria-label="Diário de hoje" className="flex items-start gap-3 rounded-2xl border bg-card p-4">
        <Moon className="mt-0.5 size-4 shrink-0 text-primary" aria-hidden />
        <p className="min-w-0 flex-1 text-sm break-words whitespace-pre-line">{saved}</p>
        <button
          type="button"
          className="-my-2 shrink-0 rounded-md py-2 text-sm font-medium text-primary underline-offset-4 hover:underline"
          onClick={() => setEditing(true)}
        >
          Editar
        </button>
      </section>
    )
  }

  if (!late && !opened && !editing) {
    return (
      <button
        type="button"
        onClick={() => setOpened(true)}
        className="flex min-h-14 items-center gap-3 rounded-2xl border bg-card px-4 text-left text-sm font-medium"
      >
        <Moon className="size-4 shrink-0 text-primary" aria-hidden />
        <span className="flex-1">Fechar o dia</span>
        <ChevronDown className="size-4 text-muted-foreground" aria-hidden />
      </button>
    )
  }

  const submit = (event: FormEvent) => {
    event.preventDefault()
    // A conversa pode ter acrescentado algo ao diário enquanto a pessoa escrevia aqui.
    const added = latest?.startsWith(saved ?? '') ? latest.slice((saved ?? '').length).trim() : ''
    close.mutate({
      day,
      ...(text.trim() !== (saved ?? '') && { text: [text.trim(), added].filter(Boolean).join('\n') }),
      done: open.filter((item) => marked(item)),
      before: latest,
    })
  }
  const nothing = text.trim() === (saved ?? '') && !open.some(marked)

  return (
    <form onSubmit={submit} aria-label="Fechar o dia" className="flex flex-col gap-3 rounded-2xl border bg-card p-4">
      {open.length > 0 && (
        <fieldset className="flex flex-col gap-2">
          <legend className="mb-2 flex items-center gap-2 text-sm font-medium">
            <Moon className="size-4 text-primary" aria-hidden />
            <span className="first-letter:uppercase">{formatDue(day, today)} também teve:</span>
          </legend>
          <div className="flex flex-wrap gap-2">
            {open.map((item) => (
              <button
                key={item.habit_id}
                type="button"
                aria-pressed={marked(item)}
                onClick={() => {
                  setTouched({ ...touched, [item.habit_id ?? 0]: !marked(item) })
                  onDraft(true)
                }}
                className={cn(
                  'flex min-h-11 items-center gap-1.5 rounded-full border px-4 text-sm text-muted-foreground transition-colors',
                  marked(item) && 'border-primary bg-accent font-medium text-accent-foreground',
                )}
              >
                {marked(item) && <Check className="size-4 shrink-0" aria-hidden />}
                {item.title}
                {item.unit !== 'check' && item.target && ` · ${formatAmount(item.target, item.unit)}`}
              </button>
            ))}
          </div>
        </fieldset>
      )}
      <label htmlFor="day-note" className="flex items-center gap-2 text-sm font-medium">
        {open.length === 0 && <Moon className="size-4 text-primary" aria-hidden />}
        {day === today ? 'Como foi o dia?' : `Como foi o dia (${formatDue(day, today)})?`}{' '}
        {open.length > 0 && <span className="font-normal text-muted-foreground">(opcional)</span>}
      </label>
      <Textarea
        id="day-note"
        value={text}
        onChange={(e) => {
          setText(e.target.value)
          onDraft(e.target.value.trim() !== (saved ?? ''))
        }}
        placeholder="Uma linha basta: o que valeu, o que aprendi."
        maxLength={4000}
        className="min-h-14"
      />
      <Button type="submit" className="h-11 self-end px-5" disabled={close.isPending || nothing}>
        Fechar o dia
      </Button>
    </form>
  )
}
