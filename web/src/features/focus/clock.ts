import type { Focus } from '@/api/client'

/** Quanto falta, em segundos. Nunca negativo: o relógio do celular pode estar adiantado. */
export function secondsLeft(focus: Pick<Focus, 'ends_at'>, now: Date): number {
  return Math.max(Math.ceil((Date.parse(focus.ends_at) - now.getTime()) / 1000), 0)
}

const two = (n: number) => String(n).padStart(2, '0')

/** 1505 → "25:05"; 3900 → "1:05:00". */
export function formatClock(seconds: number): string {
  const hours = Math.floor(seconds / 3600)
  const minutes = Math.floor((seconds % 3600) / 60)
  return hours > 0 ? `${hours}:${two(minutes)}:${two(seconds % 60)}` : `${two(minutes)}:${two(seconds % 60)}`
}
