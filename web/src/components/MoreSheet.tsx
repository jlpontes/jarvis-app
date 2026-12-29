import { Bell, LogOut } from 'lucide-react'
import { NavLink } from 'react-router'
import { useLogout } from '@/features/auth/session'
import { cn } from '@/lib/utils'
import { FormSheet } from './FormSheet'
import { MORE } from './nav'
import { ThemeChoice } from './ThemeChoice'

const ROW = 'flex min-h-12 w-full items-center gap-3 rounded-lg px-3 text-left text-sm font-medium hover:bg-muted/60'

type Props = { open: boolean; onClose: () => void; onNotices: () => void }

/** Celular: tudo o que não é do dia a dia. */
export function MoreSheet({ open, onClose, onNotices }: Props) {
  const logout = useLogout()
  return (
    <FormSheet open={open} onClose={onClose} title="Mais" description="O resto do Jarvis.">
      <nav aria-label="Mais" className="-mx-3 flex flex-col gap-5">
        {MORE.map(({ title, pages }) => (
          <div key={title}>
            <h3 className="section-title px-3 pb-1">{title}</h3>
            <div className="grid grid-cols-2">
              {pages.map(({ to, label, icon: Icon }) => (
                <NavLink key={to} to={to} onClick={onClose} className={({ isActive }) => cn(ROW, isActive && 'bg-accent text-accent-foreground')}>
                  <Icon className="size-[18px] shrink-0 text-muted-foreground" aria-hidden />
                  {label}
                </NavLink>
              ))}
              {title === 'Sistema' && (
                <button type="button" className={ROW} onClick={onNotices}>
                  <Bell className="size-[18px] shrink-0 text-muted-foreground" aria-hidden />
                  Avisos
                </button>
              )}
            </div>
          </div>
        ))}
        <div className="px-3">
          <h3 className="section-title pb-2">Aparência</h3>
          <ThemeChoice />
        </div>
        <button type="button" className={cn(ROW, 'text-muted-foreground')} onClick={() => logout.mutate()}>
          <LogOut className="size-[18px] shrink-0" aria-hidden />
          Sair do Jarvis
        </button>
      </nav>
    </FormSheet>
  )
}
