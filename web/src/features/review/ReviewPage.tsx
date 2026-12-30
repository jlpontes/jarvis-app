import { Check, ChevronLeft, ChevronRight } from 'lucide-react'
import { useState, type FormEvent, type ReactNode } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'
import type { AgendaEvent, PastReview, WeekReview } from '@/api/client'
import { ErrorState, LoadingRows } from '@/components/StatusViews'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Select } from '@/components/ui/select'
import { Textarea } from '@/components/ui/textarea'
import { eventHours } from '@/features/agenda/EventList'
import { formatMinutes } from '@/features/routine/day'
import { useChooseMode, useRoutineConfig } from '@/features/routine/useRoutine'
import { WeekHabits } from '@/features/routine/WeekView'
import { formatCents } from '@/lib/money'
import { addDays, formatDue, formatWeek, mondayOf, todayISO } from '@/lib/dates'
import { useReview, useReviewHistory, useSaveReview } from './useReview'

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/

/** A revisão da semana: quatro passos numa página só, sem ordem obrigatória. */
export function ReviewPage() {
  const [params, setParams] = useSearchParams()
  const today = todayISO()
  const asked = params.get('semana') ?? ''
  const monday = mondayOf(ISO_DATE.test(asked) ? asked : today)
  const review = useReview(monday)
  // Por semana: olhar a anterior no meio da revisão não apaga o que já foi escrito.
  const [drafts, setDrafts] = useState<Record<string, Draft>>({})
  const go = (weeks: number) => setParams({ semana: addDays(monday, weeks * 7) }, { replace: true })

  return (
    <section className="flex flex-col gap-8">
      <header className="flex items-center gap-1">
        <Button asChild variant="ghost" size="icon" className="-ml-3 size-11">
          <Link to="/rotina" aria-label="Voltar para Rotina">
            <ChevronLeft className="size-5" aria-hidden />
          </Link>
        </Button>
        <div className="min-w-0 flex-1">
          <h1 className="text-xl font-semibold tracking-tight">Revisão</h1>
          <p className="text-sm text-muted-foreground">{formatWeek(monday)}</p>
        </div>
        <Button variant="ghost" size="icon" className="size-11" aria-label="Semana anterior" onClick={() => go(-1)}>
          <ChevronLeft aria-hidden />
        </Button>
        <Button
          variant="ghost"
          size="icon"
          className="size-11"
          aria-label="Próxima semana"
          disabled={addDays(monday, 7) > today}
          onClick={() => go(1)}
        >
          <ChevronRight aria-hidden />
        </Button>
      </header>
      {review.isPending && <LoadingRows />}
      {review.isError && <ErrorState message={review.error.message} onRetry={() => void review.refetch()} />}
      {review.data && (
        <Steps
          key={monday}
          monday={monday}
          review={review.data}
          today={today}
          draft={drafts[monday] ?? {}}
          onDraft={(draft) => setDrafts({ ...drafts, [monday]: { ...drafts[monday], ...draft } })}
        />
      )}
      <History current={monday} />
    </section>
  )
}

function Step({ number, title, children }: { number: number; title: string; children: ReactNode }) {
  return (
    <section aria-label={title} className="flex flex-col gap-3">
      <h2 className="flex items-center gap-3 font-semibold">
        <span className="grid size-7 shrink-0 place-items-center rounded-full bg-accent text-sm text-accent-foreground tabular-nums">
          {number}
        </span>
        {title}
      </h2>
      {children}
    </section>
  )
}

type Draft = { learned?: string; focus?: string }
type StepsProps = { monday: string; review: WeekReview; today: string; draft: Draft; onDraft: (draft: Draft) => void }

function Steps({ monday, review, today, draft, onDraft }: StepsProps) {
  const navigate = useNavigate()
  const learned = draft.learned ?? review.learned ?? ''
  const focus = draft.focus ?? review.focus ?? ''
  const setLearned = (text: string) => onDraft({ learned: text })
  const setFocus = (text: string) => onDraft({ focus: text })
  const save = useSaveReview(monday, () => void navigate('/hoje'))
  const submit = (event: FormEvent) => {
    event.preventDefault()
    save.mutate({ learned, focus })
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-8">
      <Step number={1} title="O que eu mantive">
        <dl className="grid grid-cols-2 gap-3">
          <Total label="Hábitos mantidos" value={String(review.kept)} before={String(review.kept_before)} />
          <Total
            label="Horas no Norte"
            value={formatMinutes(review.week.north.week_minutes)}
            before={formatMinutes(review.north_before)}
          />
          <Total
            label="Gastos registrados"
            value={formatCents(review.facts.spent_cents)}
            before={formatCents(review.facts_before.spent_cents)}
          />
          <Total
            label="Tarefas concluídas"
            value={String(review.facts.tasks_done)}
            before={String(review.facts_before.tasks_done)}
          />
          {review.facts.workouts + review.facts_before.workouts > 0 && (
            <Total label="Treinos" value={String(review.facts.workouts)} before={String(review.facts_before.workouts)} />
          )}
        </dl>
        {review.facts.categories.length > 0 && (
          <p className="text-sm text-muted-foreground">
            Onde mais gastei:{' '}
            {review.facts.categories
              .slice(0, 3)
              .map((item) => `${item.category} ${formatCents(item.total_cents)}`)
              .join(', ')}
          </p>
        )}
        {review.ongoing && (
          <p className="text-xs text-muted-foreground">Esta semana ainda não acabou. A anterior conta os sete dias.</p>
        )}
        {review.week.habits.length > 0 && <WeekHabits week={review.week} />}
      </Step>

      <Step number={2} title="O que eu aprendi">
        {review.notes.length > 0 && (
          <ul aria-label="Diário da semana" className="flex flex-col gap-3 border-l pl-4">
            {review.notes.map((note) => (
              <li key={note.date} className="text-sm">
                <span className="block text-xs text-muted-foreground">{formatDue(note.date, today)}</span>
                <span className="break-words whitespace-pre-line">{note.text}</span>
              </li>
            ))}
          </ul>
        )}
        {review.learnings.length > 0 && (
          <ul aria-label="Aprendizados anotados" className="flex list-disc flex-col gap-1 pl-5 text-sm marker:text-primary">
            {review.learnings.map((note) => (
              <li key={note.id} className="break-words">
                {note.title}
              </li>
            ))}
          </ul>
        )}
        <Textarea
          aria-label="O que eu aprendi nesta semana"
          value={learned}
          onChange={(e) => setLearned(e.target.value)}
          placeholder="Uma ideia que ficou, um erro que ensinou, algo que quero lembrar."
          maxLength={4000}
        />
        {!learned && review.learnings.length > 0 && (
          <Button type="button" variant="outline" className="h-11 self-start" onClick={() => setLearned(review.learnings.map((note) => note.title).join('\n'))}>
            Começar com o que anotei
          </Button>
        )}
      </Step>

      <Step number={3} title="Como será a próxima semana">
        <ul className="divide-y panel">
          {review.next_days.map((day) => (
            <NextDay
              key={day.date}
              date={day.date}
              modeId={day.mode_id}
              today={today}
              events={review.next_events.filter((event) => event.date === day.date)}
            />
          ))}
        </ul>
      </Step>

      <Step number={4} title="O tema da próxima semana">
        <Input
          aria-label="Tema da próxima semana"
          value={focus}
          onChange={(e) => setFocus(e.target.value)}
          placeholder="Uma coisa só"
          maxLength={200}
          className="h-11"
        />
        {!focus && review.current_focus && (
          <Button type="button" variant="outline" className="h-auto min-h-11 max-w-full self-start py-2 whitespace-normal" onClick={() => setFocus(review.current_focus ?? '')}>
            Manter “{review.current_focus}”
          </Button>
        )}
        <p className="text-xs text-muted-foreground">Fica à vista em Meu dia, a semana inteira.</p>
      </Step>

      <Button type="submit" size="lg" className="h-12 gap-2" disabled={save.isPending}>
        <Check aria-hidden />
        {review.done_at ? 'Salvar revisão' : 'Concluir revisão'}
      </Button>
    </form>
  )
}

function Total({ label, value, before }: { label: string; value: string; before: string }) {
  return (
    <div className="panel p-4">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="text-xl font-semibold tracking-tight whitespace-nowrap tabular-nums sm:text-2xl">{value}</dd>
      <dd className="text-xs text-muted-foreground tabular-nums">semana anterior: {before}</dd>
    </div>
  )
}

type NextDayProps = { date: string; modeId: number; today: string; events: AgendaEvent[] }

function NextDay({ date, modeId, today, events }: NextDayProps) {
  const config = useRoutineConfig()
  const choose = useChooseMode(date)
  const label = formatDue(date, today)
  return (
    <li className="flex items-center justify-between gap-3 px-4 py-2">
      <span className="min-w-0 flex-1">
        <span className="block text-sm first-letter:uppercase">{label}</span>
        {events.map((event) => (
          <span key={event.key} className="block truncate text-xs text-muted-foreground">
            {eventHours(event)} {event.title}
          </span>
        ))}
      </span>
      <div className="w-44 shrink-0">
        <Select
          aria-label={`Modo de ${label}`}
          value={modeId}
          disabled={!config.data || choose.isPending}
          onChange={(e) => choose.mutate(Number(e.target.value))}
        >
          {(config.data?.modes ?? []).map((mode) => (
            <option key={mode.id} value={mode.id}>
              {mode.name}
            </option>
          ))}
        </Select>
      </div>
    </li>
  )
}

function History({ current }: { current: string }) {
  const history = useReviewHistory()
  const others = (history.data ?? []).filter((review) => review.week !== current)
  if (others.length === 0) return null
  return (
    <section aria-label="Semanas revistas">
      <h2 className="mb-2 section-title">Semanas revistas</h2>
      <ul className="divide-y panel">
        {others.map((review) => (
          <PastWeek key={review.week} review={review} />
        ))}
      </ul>
    </section>
  )
}

function PastWeek({ review }: { review: PastReview }) {
  return (
    <li>
      <Link to={`/revisao?semana=${review.week}`} className="flex flex-col gap-1 px-4 py-3 hover:bg-muted/50">
        <span className="text-xs text-muted-foreground">{formatWeek(review.week)}</span>
        <span className="line-clamp-3 text-sm break-words">{review.learned ?? 'Sem anotações.'}</span>
        {review.focus && <span className="text-xs text-muted-foreground">Tema escolhido: {review.focus}</span>}
      </Link>
    </li>
  )
}
