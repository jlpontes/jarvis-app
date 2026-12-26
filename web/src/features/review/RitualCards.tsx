import { ArrowRight, Check, ChevronDown, Compass, Moon } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import type { DayItem } from '@/api/client'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { formatAmount, isKept } from '@/features/routine/day'
import { useDay } from '@/features/routine/useRoutine'
import { formatWeek, todayISO } from '@/lib/dates'
import { cn } from '@/lib/utils'
import { useDayClosed } from './useDayClosed'
import { useCloseDay, useRituals } from './useReview'

/** A partir desta hora, Hoje oferece fechar o dia. De madrugada o dia já é outro. */
const EVENING = 18
/** Até esta hora ele fica recolhido: a noite ainda tem hábitos pela frente. */
const LATE = 21

/** Os rituais na hora deles: a revisão no domingo, a linha do dia à noite. Fora disso, nada. */
export function RitualCards({ hour }: { hour: number }) {
  const rituals = useRituals()
  if (!rituals.data) return null
  const { note, focus, review_week } = rituals.data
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
      {hour >= EVENING && <CloseDay key={note ?? ''} saved={note} usual={rituals.data.usual} late={hour >= LATE} />}
    </>
  )
}

/** Tudo de uma vez: os hábitos em aberto como fichas e uma linha sobre o dia. */
function CloseDay({ saved, usual, late }: { saved: string | null; usual: number[]; late: boolean }) {
  const day = useDay(todayISO())
  const open = (day.data?.items ?? []).filter((item) => item.habit_id !== null && item.target && !isKept(item) && !item.optional)
  // Só o que a pessoa quase sempre faz já vem marcado, e ela vê antes de confirmar.
  const [touched, setTouched] = useState<Record<number, boolean>>({})
  const marked = (item: DayItem) => touched[item.habit_id ?? 0] ?? usual.includes(item.habit_id ?? 0)
  const [text, setText] = useState(saved ?? '')
  const [editing, setEditing] = useState(false)
  const [closed, setClosed] = useDayClosed(todayISO())
  const [opened, setOpened] = useState(false)
  const close = useCloseDay(
    () => {
      setEditing(false)
      setClosed(true)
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
    close.mutate({
      ...(text.trim() !== (saved ?? '') && { text }),
      done: open.filter((item) => marked(item)),
      before: saved,
    })
  }
  const nothing = text.trim() === (saved ?? '') && !open.some(marked)

  return (
    <form onSubmit={submit} aria-label="Fechar o dia" className="flex flex-col gap-3 rounded-2xl border bg-card p-4">
      {open.length > 0 && (
        <fieldset className="flex flex-col gap-2">
          <legend className="mb-2 flex items-center gap-2 text-sm font-medium">
            <Moon className="size-4 text-primary" aria-hidden />
            Hoje também teve:
          </legend>
          <div className="flex flex-wrap gap-2">
            {open.map((item) => (
              <button
                key={item.habit_id}
                type="button"
                aria-pressed={marked(item)}
                onClick={() => setTouched({ ...touched, [item.habit_id ?? 0]: !marked(item) })}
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
        Como foi o dia? {open.length > 0 && <span className="font-normal text-muted-foreground">(opcional)</span>}
      </label>
      <Textarea
        id="day-note"
        value={text}
        onChange={(e) => setText(e.target.value)}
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
