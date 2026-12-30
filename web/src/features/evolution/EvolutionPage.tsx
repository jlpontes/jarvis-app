import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { call, type Period, type Series } from '@/api/client'
import { EmptyState, ErrorState, LoadingRows } from '@/components/StatusViews'
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group'
import { cn } from '@/lib/utils'
import { SeriesChart } from './SeriesChart'

const PERIODS: { value: Period; label: string }[] = [
  { value: 'quarter', label: '3 meses' },
  { value: 'half', label: '6 meses' },
  { value: 'year', label: '12 meses' },
]

const GROUPS: { title: string; has: (series: Series) => boolean }[] = [
  { title: 'Dinheiro guardado', has: (series) => series.unit === 'money' },
  { title: 'Hábitos', has: (series) => series.key.startsWith('habit-') },
  { title: 'Feitos', has: (series) => series.key === 'tasks' || series.key === 'learnings' },
]

export function EvolutionPage() {
  const [period, setPeriod] = useState<Period>('quarter')
  const query = useQuery({
    queryKey: ['evolucao', period],
    queryFn: async () => (await call('/api/evolucao/ver', { period })).data,
    placeholderData: keepPreviousData, // os gráficos não piscam ao trocar o período
  })
  const series = query.data?.series ?? []
  return (
    <section className="flex flex-col gap-6">
      <header className="flex flex-col gap-4">
        <h1 className="text-xl font-semibold tracking-tight">Evolução</h1>
        <ToggleGroup type="single" variant="outline" value={period} onValueChange={(next) => next && setPeriod(next as Period)} aria-label="Período" className="w-full sm:w-auto">
          {PERIODS.map((item) => (
            <ToggleGroupItem key={item.value} value={item.value} className="h-11 flex-1 px-5">
              {item.label}
            </ToggleGroupItem>
          ))}
        </ToggleGroup>
      </header>
      {query.isPending && <LoadingRows />}
      {query.isError && <ErrorState message={query.error.message} onRetry={() => void query.refetch()} />}
      {query.data && series.length === 0 && (
        <EmptyState title="Ainda não há o que comparar.">Os gráficos nascem do que você registra: hábitos, tarefas, investimentos e a reserva.</EmptyState>
      )}
      <div className={cn('flex flex-col gap-7 transition-opacity', query.isPlaceholderData && 'opacity-60')}>
        {GROUPS.map(({ title, has }) => {
          const found = series.filter(has)
          if (found.length === 0) return null
          return (
            <section key={title} aria-label={title}>
              <h2 className="section-title mb-2">{title}</h2>
              <div className="grid items-start gap-4 @2xl:grid-cols-2">
                {found.map((item) => (
                  <SeriesChart key={item.key} series={item} />
                ))}
              </div>
            </section>
          )
        })}
      </div>
    </section>
  )
}
