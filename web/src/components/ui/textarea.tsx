import type { ComponentProps } from 'react'
import { cn } from '@/lib/utils'

/** Texto de várias linhas, com a cara do Input. Cresce com o conteúdo onde o navegador permite. */
export function Textarea({ className, ...props }: ComponentProps<'textarea'>) {
  return (
    <textarea
      className={cn(
        'field-sizing-content min-h-20 w-full resize-none rounded-lg border border-input bg-transparent px-3 py-2.5 text-base outline-none placeholder:text-muted-foreground focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 md:text-sm dark:bg-input/30',
        className,
      )}
      {...props}
    />
  )
}
