import type { ReactNode } from 'react'
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from '@/components/ui/sheet'
import { useMediaQuery } from '@/lib/useMediaQuery'
import { cn } from '@/lib/utils'

type Props = {
  open: boolean
  onClose: () => void
  title: string
  description: string
  children: ReactNode
}

/** Painel de formulário: de baixo no celular, da direita no desktop. */
export function FormSheet({ open, onClose, title, description, children }: Props) {
  const desktop = useMediaQuery('(min-width: 768px)')
  return (
    <Sheet open={open} onOpenChange={(next) => !next && onClose()}>
      <SheetContent
        side={desktop ? 'right' : 'bottom'}
        // No celular, focar o primeiro campo abriria o teclado por cima do painel.
        onOpenAutoFocus={desktop ? undefined : (event) => event.preventDefault()}
        className={cn(desktop ? 'w-full sm:max-w-md' : 'max-h-[90dvh] rounded-t-2xl pb-[env(safe-area-inset-bottom)]')}
      >
        <SheetHeader className="px-5 pt-5">
          <SheetTitle className="text-base font-semibold">{title}</SheetTitle>
          <SheetDescription>{description}</SheetDescription>
        </SheetHeader>
        <div className="overflow-y-auto px-5 pb-5">{children}</div>
      </SheetContent>
    </Sheet>
  )
}
