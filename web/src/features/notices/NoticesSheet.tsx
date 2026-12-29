import { Bell, History, LogOut, ShieldCheck } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import type { Notice } from '@/api/client'
import { ErrorState, LoadingRows } from '@/components/StatusViews'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle, SheetTrigger } from '@/components/ui/sheet'
import { useLogout } from '@/features/auth/session'
import { formatMoment } from '@/lib/dates'
import { useMediaQuery } from '@/lib/useMediaQuery'
import { cn } from '@/lib/utils'
import { useNoticeSettings, useNotices, useSetNoticeTime, useTestNotice, type NoticeKind } from './useNotices'

const TIMES: { kind: NoticeKind; label: string; suggestion: string }[] = [
  { kind: 'summary_time', label: 'Resumo do dia', suggestion: '08:00' },
  { kind: 'evening_time', label: 'Fechar o dia', suggestion: '21:30' },
  { kind: 'review_time', label: 'Revisão de domingo', suggestion: '18:00' },
]

/** O sino da tela Hoje: hora de cada aviso, aviso de teste e os últimos avisos. */
export function NoticesSheet() {
  const [open, setOpen] = useState(false)
  const desktop = useMediaQuery('(min-width: 768px)')
  const settings = useNoticeSettings(open)
  const notices = useNotices(open)
  const test = useTestNotice()
  const logout = useLogout()

  return (
    <Sheet open={open} onOpenChange={setOpen}>
      <SheetTrigger asChild>
        <Button variant="ghost" size="icon" className="-mr-2 size-11 shrink-0" aria-label="Avisos">
          <Bell className="size-5" aria-hidden />
        </Button>
      </SheetTrigger>
      <SheetContent
        side={desktop ? 'right' : 'bottom'}
        className={cn(desktop ? 'w-full sm:max-w-md' : 'max-h-[90dvh] rounded-t-2xl pb-[env(safe-area-inset-bottom)]')}
      >
        <SheetHeader className="px-5 pt-5">
          <SheetTitle className="text-base font-semibold">Avisos</SheetTitle>
          <SheetDescription>Aparecem na tela do Mac: o resumo do dia, os rituais e as tarefas com hora marcada.</SheetDescription>
        </SheetHeader>
        <div className="flex flex-col gap-6 overflow-y-auto px-5 pb-5">
          {settings.isPending && <LoadingRows rows={1} />}
          {settings.isError && (
            <ErrorState message={settings.error.message} onRetry={() => void settings.refetch()} />
          )}
          {settings.data &&
            TIMES.map(({ kind, label, suggestion }) => (
              <NoticeTime
                key={`${kind}-${settings.data[kind] ?? 'off'}`}
                kind={kind}
                label={label}
                suggestion={suggestion}
                saved={settings.data[kind]}
              />
            ))}

          <div>
            <h3 className="mb-2 text-xs font-semibold tracking-wider text-muted-foreground uppercase">Últimos</h3>
            {notices.isPending && <LoadingRows rows={2} />}
            {notices.isError && <ErrorState message={notices.error.message} onRetry={() => void notices.refetch()} />}
            {notices.data?.length === 0 && <p className="text-sm text-muted-foreground">Nenhum aviso ainda.</p>}
            {notices.data && notices.data.length > 0 && (
              <ul className="divide-y rounded-[var(--radius)] border bg-card">
                {notices.data.map((notice) => (
                  <NoticeRow key={notice.id} notice={notice} />
                ))}
              </ul>
            )}
          </div>

          <div className="flex flex-col gap-2">
            <Button variant="outline" className="h-11" disabled={test.isPending} onClick={() => test.mutate()}>
              Mostrar um aviso de teste
            </Button>
            <p className="text-xs text-muted-foreground">
              Não apareceu? No Mac, abra Ajustes do Sistema → Notificações → Jarvis e permita.
            </p>
          </div>

          <Button asChild variant="ghost" className="-mb-4 h-11 self-start px-3 text-muted-foreground">
            <Link to="/atividade" onClick={() => setOpen(false)}>
              <History aria-hidden />
              Atividade
            </Link>
          </Button>
          <Button asChild variant="ghost" className="h-11 self-start px-3 text-muted-foreground">
            <Link to="/copia" onClick={() => setOpen(false)}>
              <ShieldCheck aria-hidden />
              Cópia de segurança
            </Link>
          </Button>
          {/* No Mac, "Sair" está na lateral. */}
          <Button variant="ghost" className="h-11 self-start px-3 text-muted-foreground md:hidden" onClick={() => logout.mutate()}>
            <LogOut aria-hidden />
            Sair do Jarvis
          </Button>
        </div>
      </SheetContent>
    </Sheet>
  )
}

type TimeProps = { kind: NoticeKind; label: string; suggestion: string; saved: string | null }

function NoticeTime({ kind, label, suggestion, saved }: TimeProps) {
  const [time, setTime] = useState(saved ?? suggestion)
  const save = useSetNoticeTime(kind)

  const submit = (event: FormEvent) => {
    event.preventDefault()
    save.mutate(time)
  }

  return (
    <form onSubmit={submit} aria-label={label} className="flex flex-col gap-2">
      <Label htmlFor={kind}>{label}{saved === null && ' (desligado)'}</Label>
      <div className="flex gap-2">
        <Input
          id={kind}
          type="time"
          value={time}
          onChange={(e) => setTime(e.target.value)}
          className="h-11 min-w-0 flex-1 tabular-nums"
          required
        />
        <Button type="submit" className="h-11 px-4" disabled={save.isPending || !time || time === saved}>
          {saved === null ? 'Ligar' : 'Salvar'}
        </Button>
        {saved !== null && (
          <Button
            type="button"
            variant="outline"
            className="h-11 px-4"
            disabled={save.isPending}
            onClick={() => save.mutate(null)}
          >
            Desligar
          </Button>
        )}
      </div>
    </form>
  )
}

function NoticeRow({ notice }: { notice: Notice }) {
  return (
    <li className="flex flex-col gap-0.5 px-4 py-3">
      <p className="flex items-baseline justify-between gap-3 text-xs text-muted-foreground">
        <span className="font-medium">{notice.title}</span>
        <span className="shrink-0 tabular-nums">{formatMoment(notice.created_at)}</span>
      </p>
      <p className="text-sm break-words">{notice.text}</p>
      {notice.sent_at === null && <p className="text-xs text-destructive">Não apareceu na tela do Mac.</p>}
    </li>
  )
}
