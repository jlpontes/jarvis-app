import { cn } from '@/lib/utils'

/** Marca do Jarvis: uma esfera de luz com um "J". O mesmo desenho do ícone do app. */
export function Logo({ className }: { className?: string }) {
  return <img src="/favicon.svg" alt="" className={cn('inline-block shrink-0 rounded-full', className)} />
}
