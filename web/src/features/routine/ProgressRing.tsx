import { Check } from 'lucide-react'
import { cn } from '@/lib/utils'

type Props = { value: number; done: boolean; full?: boolean; className?: string }

/** Anel que enche. Mínimo mantido: anel com ✓. Meta cheia: disco com ✓. */
export function ProgressRing({ value, done, full = done, className }: Props) {
  const share = Math.min(Math.max(value, 0), 1)
  return (
    <span aria-hidden className={cn('relative grid size-7 place-items-center', className)}>
      <svg viewBox="0 0 28 28" className="absolute inset-0 size-full -rotate-90">
        <circle cx="14" cy="14" r="12.5" fill="none" strokeWidth="1.75" className="stroke-input" />
        <circle
          cx="14"
          cy="14"
          r="12.5"
          fill="none"
          strokeWidth="2.25"
          strokeLinecap="round"
          pathLength={1}
          strokeDasharray={1}
          strokeDashoffset={1 - share}
          className={cn('stroke-primary transition-[stroke-dashoffset] duration-500 ease-out', share === 0 && 'opacity-0')}
        />
      </svg>
      <span
        className={cn(
          'absolute inset-0 rounded-full bg-primary transition-transform duration-300 ease-out',
          full ? 'scale-100' : 'scale-0',
        )}
      />
      <Check
        strokeWidth={3}
        className={cn(
          'relative size-3.5 transition-all duration-300',
          done ? 'scale-100 opacity-100' : 'scale-50 opacity-0',
          full ? 'text-primary-foreground' : 'text-primary',
        )}
      />
    </span>
  )
}
