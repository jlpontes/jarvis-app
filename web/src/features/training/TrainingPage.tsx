import { ChevronLeft, Upload } from 'lucide-react'
import { useRef } from 'react'
import { Link } from 'react-router'
import type { Training } from '@/api/client'
import { EmptyState, ErrorState, LoadingRows } from '@/components/StatusViews'
import { Button } from '@/components/ui/button'
import { Label } from '@/components/ui/label'
import { Select } from '@/components/ui/select'
import { formatMinutes } from '@/features/routine/day'
import { useRoutineConfig } from '@/features/routine/useRoutine'
import { formatDue, formatMoment, todayISO, shortMonth } from '@/lib/dates'
import { useImportTraining, useLinkHabit, useTraining } from './useTraining'

const HEADING = 'mb-2 text-xs font-semibold tracking-wider text-muted-foreground uppercase'

/** Os treinos do GymApp, só para ler. Quem manda no treino continua sendo o GymApp. */
export function TrainingPage() {
  const training = useTraining()
  return (
    <section className="flex flex-col gap-6">
      <header className="flex items-center gap-1">
        <Button asChild variant="ghost" size="icon" className="-ml-3 size-11">
          <Link to="/rotina" aria-label="Voltar para Rotina">
            <ChevronLeft className="size-5" aria-hidden />
          </Link>
        </Button>
        <h1 className="text-xl font-semibold tracking-tight">Treino</h1>
      </header>
      {training.isPending && <LoadingRows />}
      {training.isError && <ErrorState message={training.error.message} onRetry={() => void training.refetch()} />}
      {training.data && (
        <>
          {training.data.total === 0 ? (
            <EmptyState title="Nenhum treino por aqui ainda.">
              No GymApp, toque em Exportar backup (JSON) e traga o arquivo para este aparelho.
            </EmptyState>
          ) : (
            <Workouts data={training.data} />
          )}
          <ImportBackup data={training.data} />
          <LinkedHabit data={training.data} />
        </>
      )}
    </section>
  )
}

function Workouts({ data }: { data: Training }) {
  const today = todayISO()
  const most = Math.max(...data.weeks.map((w) => w.sessions), 1)
  return (
    <>
      <div>
        <h2 className={HEADING}>Treinos por semana</h2>
        <ol className="grid grid-cols-8 items-end gap-2 rounded-[var(--radius)] border bg-card p-4">
          {data.weeks.map((week, i) => (
            <li key={week.start} className="flex flex-col items-center gap-1.5 text-xs text-muted-foreground tabular-nums">
              <span className="font-medium text-foreground">{week.sessions}</span>
              <span aria-hidden className="flex h-16 w-full max-w-6 items-end rounded-md bg-muted">
                <span className="w-full rounded-md bg-primary" style={{ height: `${(week.sessions / most) * 100}%` }} />
              </span>
              <span className="flex flex-col items-center leading-tight">
                {week.start.slice(8)}
                {/* O mês só onde ele muda: oito datas inteiras não cabem no celular. */}
                <span className="h-4">{week.start.slice(5, 7) !== data.weeks[i - 1]?.start.slice(5, 7) && shortMonth(week.start)}</span>
              </span>
            </li>
          ))}
        </ol>
      </div>
      <div>
        <h2 className={HEADING}>Últimos</h2>
        {data.next_name && (
          <p className="mb-3 text-sm text-muted-foreground">
            Pelo seu ciclo, a próxima é <span className="font-medium text-foreground">{data.next_name}</span>.
          </p>
        )}
        <ul aria-label="Últimos treinos" className="divide-y rounded-[var(--radius)] border bg-card">
          {data.recent.map((session) => (
            <li key={session.id} className="flex items-baseline justify-between gap-3 px-4 py-3">
              <span className="min-w-0">
                <span className="block truncate text-sm font-medium">{session.name}</span>
                <span className="block text-xs text-muted-foreground">{formatDue(session.date, today)}</span>
              </span>
              <span className="shrink-0 text-sm text-muted-foreground tabular-nums">
                {formatMinutes(session.minutes)} · {session.sets} {session.sets === 1 ? 'série' : 'séries'}
              </span>
            </li>
          ))}
        </ul>
      </div>
      {data.weight_g !== null && data.weight_date !== null && (
        <p className="flex items-baseline justify-between gap-3 rounded-[var(--radius)] border bg-card p-4">
          <span className="text-sm text-muted-foreground">Peso, {formatDue(data.weight_date, today)}</span>
          <span className="text-right">
            <span className="block text-lg font-semibold tabular-nums">{formatKg(data.weight_g)}</span>
            {data.weight_change_g !== null && (
              <span className="block text-xs text-muted-foreground tabular-nums">
                {data.weight_change_g > 0 && '+'}
                {formatKg(data.weight_change_g)} em cerca de 4 semanas
              </span>
            )}
          </span>
        </p>
      )}
    </>
  )
}

function formatKg(grams: number): string {
  return `${(grams / 1000).toLocaleString('pt-BR', { minimumFractionDigits: 1, maximumFractionDigits: 1 })} kg`
}

function ImportBackup({ data }: { data: Training }) {
  const input = useRef<HTMLInputElement>(null)
  const importing = useImportTraining()
  return (
    <div className="flex flex-col gap-2">
      <Button variant="outline" className="h-11 gap-2" disabled={importing.isPending} onClick={() => input.current?.click()}>
        <Upload aria-hidden />
        {importing.isPending ? 'Lendo…' : 'Trazer backup do GymApp'}
      </Button>
      <input
        ref={input}
        type="file"
        accept=".json,application/json"
        aria-label="Backup do GymApp"
        className="hidden"
        onChange={(event) => {
          const file = event.target.files?.[0]
          if (file) importing.mutate(file)
          event.target.value = '' // escolher o mesmo arquivo de novo também conta
        }}
      />
      <p className="text-xs text-muted-foreground">
        {data.exported_at
          ? `Dados do backup de ${formatMoment(data.exported_at)}. Trazer outro só acrescenta o que falta.`
          : 'O Jarvis só lê o arquivo. Nada muda no GymApp.'}
      </p>
    </div>
  )
}

function LinkedHabit({ data }: { data: Training }) {
  const config = useRoutineConfig()
  const link = useLinkHabit()
  const habits = (config.data?.habits ?? []).filter((h) => h.unit !== 'pages')
  if (habits.length === 0) return null
  return (
    <div className="flex flex-col gap-2">
      <Label htmlFor="linked-habit">Os treinos registram o hábito</Label>
      <Select
        id="linked-habit"
        value={data.habit_id ?? ''}
        disabled={link.isPending}
        onChange={(e) => link.mutate(e.target.value ? Number(e.target.value) : null)}
      >
        <option value="">Nenhum</option>
        {habits.map((habit) => (
          <option key={habit.id} value={habit.id}>
            {habit.name}
          </option>
        ))}
      </Select>
    </div>
  )
}
