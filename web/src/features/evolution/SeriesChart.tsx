import { useState, type PointerEvent } from 'react'
import type { ChartPoint, Series } from '@/api/client'
import { formatMonth } from '@/lib/dates'
import { cn } from '@/lib/utils'
import { heightOf, scaleOf, segments, type Scale } from './scale'

const dayMonth = (iso: string) => `${iso.slice(8)}/${iso.slice(5, 7)}`

/** "de 09/11 a 15/11", "novembro de 2026" ou "15/11/26", conforme o intervalo. */
export function whenOf(point: ChartPoint): string {
  if (point.start === point.end) return `${dayMonth(point.end)}/${point.end.slice(2, 4)}`
  const days = (Date.parse(point.end) - Date.parse(point.start)) / 86_400_000
  return days > 7 ? formatMonth(point.start.slice(0, 7)) : `${dayMonth(point.start)} a ${dayMonth(point.end)}`
}

/** O intervalo que abre escrito: o de agora ou, se ele mal começou, o anterior. */
export function firstShown({ form, points }: Series): number {
  const last = points.findLastIndex((point) => point.value !== null)
  const justBegan = form === 'bars' && last > 0 && points[last].open && points[last].value === 0
  return justBegan && points[last - 1].value !== null ? last - 1 : last
}

type Props = { series: Series; bare?: boolean }

/**
 * Um gráfico no tempo. O valor escolhido fica escrito em cima, e não num balão: no celular, o dedo
 * cobriria o balão. Arrastar, passar o mouse ou usar as setas troca o ponto.
 */
export function SeriesChart({ series, bare = false }: Props) {
  const [picked, setPicked] = useState<number | null>(null)
  const { points, target } = series
  const last = firstShown(series)
  if (last < 0) return null
  const index = picked ?? last
  const point = points[index]
  const known = points.filter((item) => item.value !== null)
  const scale = scaleOf(series)
  // Um valor que nunca mudou não precisa de gráfico.
  const enough = series.form === 'bars' || new Set(known.map((item) => item.value)).size > 1

  return (
    <figure className={cn('flex min-w-0 flex-col gap-3', !bare && 'panel p-4')} aria-label={series.title}>
      <figcaption className="flex flex-col">
        {!bare && <span className="text-sm font-medium break-words">{series.title}</span>}
        <span className="text-lg font-semibold tracking-tight">{point.text}</span>
        <span className="text-xs text-muted-foreground tabular-nums">
          {whenOf(point)}
          {point.estimated && ', com estimativa'}
          {point.open && series.form === 'bars' && ', ainda em andamento'}
        </span>
      </figcaption>
      {enough ? (
        <Plot series={series} scale={scale} index={index} picked={picked !== null} onPick={setPicked} />
      ) : (
        <p className="text-xs text-muted-foreground">A linha aparece quando este valor mudar.</p>
      )}
      {target && <p className="text-xs text-muted-foreground tabular-nums">Linha tracejada: o alvo, {target.text}.</p>}
      {points.some((item) => item.estimated) && <p className="text-xs text-muted-foreground">Pontilhado: rendimento estimado, até o próximo saldo real.</p>}
      {series.notes.map((note) => (
        <p key={note} className="text-xs text-muted-foreground tabular-nums">
          {note}
        </p>
      ))}
      {enough && (
        <details className="text-xs">
          <summary className="-my-2 flex min-h-11 cursor-pointer items-center text-muted-foreground hover:text-foreground">Ver os números</summary>
          <table className="w-full tabular-nums">
            <caption className="sr-only">{series.title}</caption>
            <tbody className="divide-y">
              {known.toReversed().map((item) => (
                <tr key={item.end}>
                  <th scope="row" className="py-1.5 pr-3 text-left font-normal text-muted-foreground">
                    {whenOf(item)}
                  </th>
                  <td className="py-1.5 text-right">
                    {item.text}
                    {item.estimated && ', com estimativa'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      )}
    </figure>
  )
}

type PlotProps = { series: Series; scale: Scale; index: number; picked: boolean; onPick: (index: number | null) => void }

function Plot({ series, scale, index, picked, onPick }: PlotProps) {
  const { points, form, target } = series
  const point = points[index]
  const middle = Math.floor(points.length / 2)
  const pick = (event: PointerEvent<HTMLDivElement>) => {
    const box = event.currentTarget.getBoundingClientRect()
    const at = Math.floor(((event.clientX - box.left) / box.width) * points.length)
    onPick(Math.min(points.length - 1, Math.max(0, at)))
  }
  return (
    <div className="grid grid-cols-[auto_1fr] gap-x-2">
      <div aria-hidden className="relative h-36 text-right text-xs text-muted-foreground tabular-nums">
        {/* A maior marca, invisível, dá a largura da coluna. */}
        <span className="invisible">{scale.ticks.reduce((a, b) => (b.label.length > a.length ? b.label : a), '')}</span>
        {scale.ticks.map((tick) => (
          <span key={tick.value} className="absolute right-0 translate-y-1/2 whitespace-nowrap" style={{ bottom: `${heightOf(tick.value, scale)}%` }}>
            {tick.label}
          </span>
        ))}
      </div>
      <div
        onPointerMove={pick}
        onPointerDown={pick}
        onPointerLeave={(event) => event.pointerType === 'mouse' && onPick(null)}
        className="relative h-36 touch-pan-y rounded-sm select-none has-focus-visible:ring-2 has-focus-visible:ring-ring"
      >
        {/* Invisível: dá as setas do teclado e a leitura em voz alta. O dedo e o mouse vão na área toda. */}
        <input
          type="range"
          min={0}
          max={points.length - 1}
          value={index}
          onChange={(event) => onPick(Number(event.target.value))}
          aria-label={`${series.title}, no tempo`}
          aria-valuetext={`${whenOf(point)}: ${point.text}`}
          className="pointer-events-none absolute inset-0 size-full opacity-0"
        />
        {scale.ticks.map((tick) => (
          <span key={tick.value} aria-hidden className="absolute inset-x-0 h-px bg-border" style={{ bottom: `${heightOf(tick.value, scale)}%` }} />
        ))}
        {form === 'bars' ? (
          <span aria-hidden className="absolute inset-0 flex">
            {points.map((item, i) => (
              <span key={item.end} className="flex h-full min-w-0 flex-1 items-end justify-center px-px">
                <span
                  className={cn('w-full max-w-6 rounded-t bg-chart-1', item.open && 'opacity-50', picked && i !== index && 'opacity-40')}
                  style={{ height: `${item.value === null ? 0 : heightOf(item.value, scale)}%` }}
                />
              </span>
            ))}
          </span>
        ) : (
          <Line series={series} scale={scale} index={index} picked={picked} />
        )}
        {target && <span aria-hidden className="absolute inset-x-0 border-t-[1.5px] border-dashed border-muted-foreground" style={{ bottom: `${heightOf(target.value, scale)}%` }} />}
      </div>
      <span />
      <div aria-hidden className="mt-1.5 flex justify-between text-xs text-muted-foreground tabular-nums">
        <span>{dayMonth(points[0].start)}</span>
        {points.length > 6 && <span>{dayMonth(points[middle].start)}</span>}
        <span>{form === 'line' || points.at(-1)?.open ? 'hoje' : dayMonth(points[points.length - 1].end)}</span>
      </div>
    </div>
  )
}

function Line({ series, scale, index, picked }: Omit<PlotProps, 'onPick'>) {
  const { points } = series
  const point = points[index]
  const left = `${((index + 0.5) / points.length) * 100}%`
  return (
    <>
      <svg aria-hidden viewBox="0 0 100 100" preserveAspectRatio="none" className="absolute inset-0 size-full overflow-visible">
        {segments(points, scale).map((part) => (
          <path
            key={part.path}
            d={part.path}
            fill="none"
            stroke="var(--chart-1)"
            strokeWidth={2}
            strokeLinecap="round"
            strokeLinejoin="round"
            strokeDasharray={part.estimated ? '1 5' : undefined}
            vectorEffect="non-scaling-stroke"
          />
        ))}
      </svg>
      {picked && <span aria-hidden className="absolute inset-y-0 w-px bg-muted-foreground/50" style={{ left }} />}
      {point.value !== null && (
        <span
          aria-hidden
          className="absolute size-2.5 -translate-x-1/2 translate-y-1/2 rounded-full bg-chart-1 ring-2 ring-card"
          style={{ left, bottom: `${heightOf(point.value, scale)}%` }}
        />
      )}
    </>
  )
}
