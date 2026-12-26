import { ArrowRight, Compass, Moon } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { formatWeek } from '@/lib/dates'
import { useRituals, useSaveDay } from './useReview'

/** A partir desta hora, Hoje oferece fechar o dia. De madrugada o dia já é outro. */
const EVENING = 18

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
      {hour >= EVENING && <CloseDay key={note ?? ''} saved={note} />}
    </>
  )
}

function CloseDay({ saved }: { saved: string | null }) {
  const [text, setText] = useState(saved ?? '')
  const [editing, setEditing] = useState(false)
  const save = useSaveDay(() => setEditing(false))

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

  const submit = (event: FormEvent) => {
    event.preventDefault()
    save.mutate(text)
  }
  return (
    <form onSubmit={submit} aria-label="Fechar o dia" className="flex flex-col gap-3 rounded-2xl border bg-card p-4">
      <label htmlFor="day-note" className="flex items-center gap-2 text-sm font-medium">
        <Moon className="size-4 text-primary" aria-hidden />
        Como foi o dia?
      </label>
      <Textarea
        id="day-note"
        value={text}
        onChange={(e) => setText(e.target.value)}
        placeholder="Uma linha basta: o que valeu, o que aprendi."
        maxLength={4000}
        className="min-h-14"
      />
      <Button type="submit" className="h-11 self-end px-5" disabled={save.isPending || (!text.trim() && !saved)}>
        Fechar o dia
      </Button>
    </form>
  )
}
