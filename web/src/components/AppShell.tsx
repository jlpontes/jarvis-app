import { BookOpen, CalendarDays, CheckSquare, LogOut, MessageCircle, Repeat, Search, Sun, Wallet, type LucideIcon } from 'lucide-react'
import { Suspense, useState } from 'react'
import { Navigate, NavLink, Outlet, useLocation } from 'react-router'
import { Button } from '@/components/ui/button'
import { Logo } from '@/components/Logo'
import { ErrorState, LoadingRows } from '@/components/StatusViews'
import { useLogout, useSession } from '@/features/auth/session'
import { Palette } from '@/features/palette/Palette'
import { cn } from '@/lib/utils'

type NavItem = { to: string; label: string; icon: LucideIcon }

/** As cinco da barra do celular. */
const NAV: NavItem[] = [
  { to: '/hoje', label: 'Hoje', icon: Sun },
  { to: '/conversa', label: 'Conversa', icon: MessageCircle },
  { to: '/rotina', label: 'Rotina', icon: Repeat },
  { to: '/tarefas', label: 'Tarefas', icon: CheckSquare },
  { to: '/financas', label: 'Finanças', icon: Wallet },
]
/** Só na lateral; no celular ficam dentro de Rotina. */
const MORE: NavItem[] = [
  { to: '/agenda', label: 'Agenda', icon: CalendarDays },
  { to: '/aprendizado', label: 'Aprendizado', icon: BookOpen },
]

/** Só deixa passar com sessão; sem ela, vai para /login e volta depois. */
export function RequireAuth() {
  const session = useSession()
  const location = useLocation()

  if (session.isPending) {
    return <output aria-label="Carregando" className="block min-h-dvh" />
  }
  if (session.isError) {
    return (
      <main className="mx-auto flex min-h-dvh max-w-sm flex-col justify-center px-4">
        <ErrorState message={session.error.message} onRetry={() => void session.refetch()} />
      </main>
    )
  }
  if (!session.data) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />
  }
  return <AppShell />
}

function AppShell() {
  const logout = useLogout()
  const { pathname } = useLocation()
  const [searching, setSearching] = useState(false)

  return (
    <div className="min-h-dvh md:grid md:grid-cols-[14rem_1fr]">
      {/* Desktop: sidebar */}
      <aside className="sticky top-0 hidden h-dvh flex-col gap-6 border-r bg-sidebar px-3 py-5 md:flex">
        <div className="flex items-center gap-2.5 px-2">
          <Logo className="size-7 text-sm" />
          <span className="font-semibold tracking-tight">Jarvis</span>
        </div>
        <button
          type="button"
          onClick={() => setSearching(true)}
          className="flex h-10 items-center gap-3 rounded-[var(--radius)] border bg-background px-3 text-sm text-muted-foreground transition-colors hover:text-foreground"
        >
          <Search className="size-[18px]" aria-hidden />
          <span className="flex-1 text-left">Procurar</span>
          <kbd className="font-sans text-xs">⌘K</kbd>
        </button>
        <nav aria-label="Principal" className="flex flex-col gap-1">
          {[...NAV, ...MORE].map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) =>
                cn(
                  'flex h-10 items-center gap-3 rounded-[var(--radius)] px-3 text-sm font-medium text-muted-foreground transition-colors hover:bg-muted hover:text-foreground',
                  isActive && 'bg-sidebar-accent text-sidebar-accent-foreground hover:bg-sidebar-accent hover:text-sidebar-accent-foreground',
                )
              }
            >
              <Icon className="size-[18px]" aria-hidden />
              {label}
            </NavLink>
          ))}
        </nav>
        <Button
          variant="ghost"
          className="mt-auto h-10 justify-start gap-3 px-3 text-muted-foreground"
          onClick={() => logout.mutate()}
        >
          <LogOut className="size-[18px]" aria-hidden />
          Sair
        </Button>
      </aside>

      <div className="flex min-w-0 flex-col">
        {/* Celular: cabeçalho fino com a marca e o "Sair" */}
        <header className="flex items-center justify-between px-4 pt-[max(0.75rem,env(safe-area-inset-top))] pb-1 md:hidden">
          <div className="flex items-center gap-2">
            <Logo className="size-6 text-xs" />
            <span className="text-sm font-semibold tracking-tight">Jarvis</span>
          </div>
          <div className="flex items-center gap-1">
            <Button variant="ghost" size="icon" className="size-11" aria-label="Procurar" onClick={() => setSearching(true)}>
              <Search className="size-5" aria-hidden />
            </Button>
            <Button variant="ghost" size="icon" className="size-11" aria-label="Sair" onClick={() => logout.mutate()}>
              <LogOut className="size-[18px]" aria-hidden />
            </Button>
          </div>
        </header>

        <main
          key={pathname}
          className={cn(
            'mx-auto w-full max-w-[40rem] flex-1 px-4 pt-3 pb-[calc(5.5rem+env(safe-area-inset-bottom))] animate-in fade-in-0 duration-200 motion-reduce:animate-none md:px-8 md:pt-10 md:pb-16',
            pathname === '/hoje' && 'xl:max-w-[68rem]',
          )}
        >
          <Suspense fallback={<LoadingRows />}>
            <Outlet />
          </Suspense>
        </main>
      </div>

      {/* Celular: navegação inferior */}
      <nav
        aria-label="Principal"
        className="fixed inset-x-0 bottom-0 z-40 grid grid-cols-5 border-t bg-background/95 pb-[env(safe-area-inset-bottom)] backdrop-blur md:hidden"
      >
        {NAV.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            className={({ isActive }) =>
              cn(
                'flex h-16 flex-col items-center justify-center gap-1 text-xs font-medium text-muted-foreground',
                isActive && 'text-primary',
              )
            }
          >
            <Icon className="size-[22px]" aria-hidden />
            {label}
          </NavLink>
        ))}
      </nav>
      <Palette open={searching} onOpenChange={setSearching} />
    </div>
  )
}
