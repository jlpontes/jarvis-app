import { useRituals } from '@/features/review/useReview'
import { todayISO } from '@/lib/dates'

/** O tema escolhido na revisão de domingo. */
export function ThemeOfWeek() {
  const focus = useRituals(todayISO()).data?.focus
  if (!focus) return null
  return (
    <p className="text-sm">
      <span className="text-muted-foreground">Tema da semana: </span>
      <span className="font-medium break-words">{focus}</span>
    </p>
  )
}
