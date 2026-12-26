import type { Focus } from '@/api/client'
import { Button } from '@/components/ui/button'
import { clockOf } from '@/lib/dates'
import { useNow } from '@/lib/useNow'
import { formatClock, secondsLeft } from './clock'
import { useStopFocus } from './useFocus'

/** O foco em andamento: quanto falta, e dois jeitos de parar. */
export function FocusCard({ focus }: { focus: Focus }) {
  const now = useNow(1000)
  const stop = useStopFocus()
  const left = secondsLeft(focus, now)
  const share = Math.min(left / (focus.minutes * 60), 1)
  const until = clockOf(new Date(focus.ends_at))

  return (
    <section
      aria-label="Foco"
      className="flex flex-wrap items-center gap-x-5 gap-y-4 rounded-2xl border bg-gradient-to-br from-accent to-card p-5"
    >
      <div className="relative grid size-24 shrink-0 place-items-center">
        <svg viewBox="0 0 96 96" className="absolute inset-0 size-full -rotate-90" aria-hidden>
          <circle cx="48" cy="48" r="44" fill="none" strokeWidth="4" className="stroke-input" />
          <circle
            cx="48"
            cy="48"
            r="44"
            fill="none"
            strokeWidth="4"
            strokeLinecap="round"
            pathLength={1}
            strokeDasharray={1}
            strokeDashoffset={1 - share}
            className="stroke-primary transition-[stroke-dashoffset] duration-1000 ease-linear motion-reduce:transition-none"
          />
        </svg>
        {/* Um leitor de tela não precisa ouvir cada segundo: a hora do fim está ao lado. */}
        <span role="timer" aria-live="off" className="relative text-lg font-semibold tabular-nums">
          {formatClock(left)}
        </span>
      </div>
      <div className="min-w-0 flex-1">
        <p className="text-xs font-semibold tracking-wider text-accent-foreground uppercase">Foco</p>
        <p className="mt-1 text-lg font-semibold tracking-tight text-balance break-words">{focus.title}</p>
        <p className="mt-0.5 text-sm text-muted-foreground tabular-nums">
          {focus.minutes} min, até as {until}
        </p>
      </div>
      <div className="flex w-full gap-2">
        <Button className="h-11 flex-1" disabled={stop.isPending} onClick={() => stop.mutate(true)}>
          {focus.habit_id === null ? 'Terminar' : 'Terminar e anotar'}
        </Button>
        <Button variant="ghost" className="h-11 text-muted-foreground" disabled={stop.isPending} onClick={() => stop.mutate(false)}>
          Descartar
        </Button>
      </div>
    </section>
  )
}
