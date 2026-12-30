import { Bell, ChevronDown, LogOut, Menu, Search, type LucideIcon } from 'lucide-react'
import { Suspense, useState, type ReactNode } from 'react'
import { Navigate, NavLink, Outlet, useLocation } from 'react-router'
import { Button } from '@/components/ui/button'
import { Logo } from '@/components/Logo'
import { ErrorState, LoadingRows } from '@/components/StatusViews'
import { AssistantProvider, SideDock } from '@/features/assistant/AssistantDock'
import { useDock } from '@/features/assistant/dock'
import { useAssistant, useOpenQuestions } from '@/features/assistant/useAssistant'
import { useLogout, useSession } from '@/features/auth/session'
import { useFocusWatch } from '@/features/focus/useFocus'
import { NoticesSheet } from '@/features/notices/NoticesSheet'
import { Palette } from '@/features/palette/Palette'
import { useSpeaking } from '@/features/voice/speech'
import { cn } from '@/lib/utils'
import { MoreSheet } from './MoreSheet'
import { DAY, MONEY, MORE, sectionOf } from './nav'
import { ThemeChoice } from './ThemeChoice'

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
  return (
    <AssistantProvider>
      <AppShell />
    </AssistantProvider>
  )
}

/** O que o assistente está fazendo, visto de qualquer tela. */
function useJarvis() {
  const dock = useDock()
  const { pathname } = useLocation()
  const { data } = useAssistant()
  const busy = useOpenQuestions().length > 0
  const speaking = useSpeaking() !== null
  const latest = data ? (data.turns.at(-1)?.id ?? 0) : null
  const visible = dock.open || pathname === '/conversa'
  const [seen, setSeen] = useState<number | null>(null)
  if (latest !== null && latest !== seen && (visible || seen === null)) setSeen(latest)
  const fresh = !visible && latest !== null && seen !== null && latest > seen
  return { dock, visible, active: busy || speaking, fresh, status: busy ? 'pensando' : speaking ? 'falando' : fresh ? 'resposta nova' : null }
}

function JarvisMark({ active, fresh, className }: { active: boolean; fresh: boolean; className: string }) {
  return (
    <span className="relative">
      <Logo className={cn(className, active && 'animate-pulse motion-reduce:animate-none')} />
      {fresh && <span aria-hidden className="absolute -top-0.5 -right-0.5 size-2.5 rounded-full border-2 border-background bg-primary" />}
    </span>
  )
}

const SIDE =
  'flex h-10 w-full items-center gap-3 rounded-[var(--radius)] px-3 text-left text-sm font-medium text-muted-foreground transition-colors hover:bg-muted hover:text-foreground'
const SIDE_ON = 'bg-sidebar-accent text-sidebar-accent-foreground hover:bg-sidebar-accent hover:text-sidebar-accent-foreground'

type SideProps = { to: string; icon: LucideIcon; on?: boolean; children: ReactNode }

function SideLink({ to, icon: Icon, on, children }: SideProps) {
  return (
    <NavLink to={to} className={({ isActive }) => cn(SIDE, (on ?? isActive) && SIDE_ON)}>
      <Icon className="size-[18px]" aria-hidden />
      {children}
    </NavLink>
  )
}

const MORE_OPEN = 'jarvis:mais'

function Sidebar({ onSearch, onNotices }: { onSearch: () => void; onNotices: () => void }) {
  const logout = useLogout()
  const { pathname } = useLocation()
  const section = sectionOf(pathname)
  const { dock, active, fresh, status } = useJarvis()
  const [more, setMore] = useState(() => localStorage.getItem(MORE_OPEN) === '1')
  const expanded = more || section === 'more' // a tela aberta nunca some do menu
  return (
    <aside className="sticky top-0 hidden h-dvh flex-col gap-5 overflow-y-auto border-r bg-sidebar px-3 py-5 md:flex">
      <button
        type="button"
        onClick={() => (dock.open ? dock.hide() : dock.show('write'))}
        aria-expanded={dock.open}
        className="flex h-12 items-center gap-2.5 rounded-[var(--radius)] px-2 text-left transition-colors hover:bg-muted"
      >
        <JarvisMark active={active} fresh={fresh} className="size-8" />
        <span className="flex-1 font-semibold tracking-tight">Jarvis</span>
        {status && <span className="text-xs text-muted-foreground">{status}</span>}
      </button>
      <button
        type="button"
        onClick={onSearch}
        className="flex h-10 shrink-0 items-center gap-3 rounded-[var(--radius)] border bg-background px-3 text-sm text-muted-foreground transition-colors hover:text-foreground"
      >
        <Search className="size-[18px]" aria-hidden />
        <span className="flex-1 text-left">Procurar</span>
        <kbd className="font-sans text-xs">⌘K</kbd>
      </button>
      <nav aria-label="Principal" className="flex flex-col gap-1">
        <SideLink to={DAY.to} icon={DAY.icon} on={section === 'day'}>
          {DAY.label}
        </SideLink>
        <SideLink to={MONEY.to} icon={MONEY.icon} on={section === 'money'}>
          {MONEY.label}
        </SideLink>
        <button
          type="button"
          aria-expanded={expanded}
          disabled={section === 'more'}
          className={cn(SIDE, 'mt-3')}
          onClick={() => {
            setMore(!more)
            localStorage.setItem(MORE_OPEN, more ? '0' : '1')
          }}
        >
          <span className="flex-1">Mais</span>
          <ChevronDown className={cn('size-4 transition-transform', expanded && 'rotate-180')} aria-hidden />
        </button>
        {expanded && (
          <>
            {MORE.map(({ title, pages }) => (
              <div key={title} className="flex flex-col gap-0.5 not-first:mt-2">
                {pages.map(({ to, label, icon }) => (
                  <SideLink key={to} to={to} icon={icon}>
                    {label}
                  </SideLink>
                ))}
              </div>
            ))}
            <button type="button" className={SIDE} onClick={onNotices}>
              <Bell className="size-[18px]" aria-hidden />
              Avisos
            </button>
          </>
        )}
      </nav>
      <div className="mt-auto flex flex-col gap-2">
        <ThemeChoice compact />
        <button type="button" className={SIDE} onClick={() => logout.mutate()}>
          <LogOut className="size-[18px]" aria-hidden />
          Sair
        </button>
      </div>
    </aside>
  )
}

const TAB = 'flex h-16 flex-col items-center justify-center gap-1 text-xs font-medium text-muted-foreground'

/** Celular: três lugares só, com o assistente no meio. */
function BottomBar() {
  const section = sectionOf(useLocation().pathname)
  const { dock, visible, active, fresh, status } = useJarvis()
  const tab = ({ to, label, icon: Icon }: typeof DAY, on: boolean) => (
    <NavLink to={to} className={cn(TAB, on && 'text-primary')}>
      <Icon className="size-[22px]" aria-hidden />
      {label}
    </NavLink>
  )
  return (
    <nav
      aria-label="Principal"
      className="fixed inset-x-0 bottom-0 z-40 grid grid-cols-3 border-t bg-background/95 pb-[env(safe-area-inset-bottom)] backdrop-blur md:hidden"
    >
      {tab(DAY, section === 'day')}
      <button type="button" className={cn(TAB, visible && 'text-primary')} onClick={() => dock.show()}>
        <JarvisMark active={active} fresh={fresh} className="size-8" />
        <span>
          Jarvis
          {status && <span className="sr-only">, {status}</span>}
        </span>
      </button>
      {tab(MONEY, section === 'money')}
    </nav>
  )
}

function AppShell() {
  const { pathname, state } = useLocation()
  const handed = (state as { handed?: number } | null)?.handed ?? ''
  const [searching, setSearching] = useState(false)
  const [more, setMore] = useState(false)
  const [notices, setNotices] = useState(false)
  const { open } = useDock()
  const wide = ['/hoje', '/dia', '/financas', '/evolucao'].includes(pathname)
  useFocusWatch()

  return (
    <div className={cn('min-h-dvh md:grid md:grid-cols-[14rem_minmax(0,1fr)]', open && 'xl:grid-cols-[14rem_minmax(0,1fr)_24rem]')}>
      <Sidebar onSearch={() => setSearching(true)} onNotices={() => setNotices(true)} />

      <div className="flex min-w-0 flex-col">
        <header className="flex items-center justify-between px-4 pt-[max(0.75rem,env(safe-area-inset-top))] pb-1 md:hidden">
          <span className="text-sm font-semibold tracking-tight">Jarvis</span>
          <div className="-mr-2 flex items-center">
            <Button variant="ghost" size="icon" className="size-11" aria-label="Procurar" onClick={() => setSearching(true)}>
              <Search className="size-5" aria-hidden />
            </Button>
            <Button variant="ghost" size="icon" className="size-11" aria-label="Mais" onClick={() => setMore(true)}>
              <Menu className="size-5" aria-hidden />
            </Button>
          </div>
        </header>

        <main
          key={`${pathname}${handed}`}
          className={cn(
            '@container mx-auto w-full max-w-[40rem] flex-1 px-4 pt-3 pb-[calc(5.5rem+env(safe-area-inset-bottom))] animate-in fade-in-0 duration-200 motion-reduce:animate-none md:px-8 md:pt-10 md:pb-16',
            wide && 'xl:max-w-[68rem]',
          )}
        >
          <Suspense fallback={<LoadingRows />}>
            <Outlet />
          </Suspense>
        </main>
      </div>

      <SideDock />
      <BottomBar />
      <Palette open={searching} onOpenChange={setSearching} />
      <MoreSheet
        open={more}
        onClose={() => setMore(false)}
        onNotices={() => {
          setMore(false)
          setNotices(true)
        }}
      />
      <NoticesSheet open={notices} onOpenChange={setNotices} />
    </div>
  )
}
