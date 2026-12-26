import { Check, ChevronDown, ChevronLeft } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'
import type { SetupStep } from '@/api/client'
import { ErrorState, LoadingRows } from '@/components/StatusViews'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { ClassesStep } from './ClassesStep'
import { BillsStep, IncomeStep, ReserveStep } from './MoneySteps'
import { RoutineStep } from './RoutineStep'
import { useSetup, useSetupAction } from './useSetup'

type Key = SetupStep['key']

/** Onde continuar depois de pronto. */
const SCREENS: Record<Key, { to: string; label: string }> = {
  routine: { to: '/rotina/ajustes', label: 'Abrir os ajustes da rotina' },
  income: { to: '/financas', label: 'Abrir Finanças' },
  bills: { to: '/financas', label: 'Abrir Finanças' },
  classes: { to: '/agenda', label: 'Abrir a Agenda' },
  reserve: { to: '/financas', label: 'Abrir Finanças' },
  statement: { to: '/faturas', label: 'Trazer uma fatura' },
  investments: { to: '/investimentos', label: 'Cadastrar um investimento' },
}

export function SetupPage() {
  const setup = useSetup()
  const [chosen, setChosen] = useState<Key | 'none' | null>(null)
  const next = setup.data?.steps.find((step) => step.state === 'todo')
  const open = chosen ?? next?.key // sozinho, abre o próximo que falta

  return (
    <section className="mx-auto flex w-full max-w-2xl flex-col gap-6">
      <header>
        <Link to="/hoje" className="-ml-2 inline-flex h-11 items-center gap-1 rounded-md px-2 text-sm text-muted-foreground hover:text-foreground">
          <ChevronLeft className="size-4" aria-hidden />
          Hoje
        </Link>
        <h1 className="text-xl font-semibold tracking-tight">Primeiros passos</h1>
        <p className="mt-1 text-sm text-balance text-muted-foreground">
          Quanto mais o Jarvis sabe, mais ele resolve sozinho. Faça na ordem que quiser e pule o que não usa. Tudo fica neste
          computador.
        </p>
      </header>
      {setup.isPending && <LoadingRows />}
      {setup.isError && <ErrorState message={setup.error.message} onRetry={() => void setup.refetch()} />}
      {setup.data && (
        <ol className="divide-y rounded-[var(--radius)] border bg-card">
          {setup.data.steps.map((step) => (
            <StepRow
              key={step.key}
              step={step}
              open={open === step.key}
              onToggle={() => setChosen(open === step.key ? 'none' : step.key)}
              onDone={() => setChosen((now) => (now === step.key ? null : now))}
              onStay={() => setChosen((now) => now ?? step.key)}
            />
          ))}
        </ol>
      )}
      {setup.data && !next && <p className="text-sm text-muted-foreground">Tudo pronto. Daqui em diante é só usar.</p>}
    </section>
  )
}

type RowProps = { step: SetupStep; open: boolean; onToggle: () => void; onDone: () => void; onStay: () => void }

function StepRow({ step, open, onToggle, onDone, onStay }: RowProps) {
  const skip = useSetupAction('/api/inicio/pular')
  const done = step.state === 'done'
  const screen = SCREENS[step.key]
  // Aberto uma vez, continua montado: fechar para olhar outro passo não apaga o que foi digitado.
  const [seen, setSeen] = useState(open)
  if (open && !seen) setSeen(true)
  return (
    <li>
      <button type="button" aria-expanded={open} onClick={onToggle} className="flex min-h-14 w-full items-center gap-3 px-4 py-3 text-left">
        <span
          aria-hidden
          className={cn('flex size-6 shrink-0 items-center justify-center rounded-full border', done && 'border-primary bg-primary text-primary-foreground')}
        >
          {done && <Check className="size-4" />}
        </span>
        <span className="min-w-0 flex-1">
          <span className="block text-sm font-medium">
            {step.title}
            {done && <span className="sr-only">, pronto</span>}
            {step.state === 'skipped' && <span className="font-normal text-muted-foreground"> · pulado</span>}
          </span>
          <span className="block text-xs text-muted-foreground">{step.detail}</span>
        </span>
        <ChevronDown className={cn('size-4 shrink-0 text-muted-foreground transition-transform', open && 'rotate-180')} aria-hidden />
      </button>
      {seen && (
        <div hidden={!open}>
          <div className="flex flex-col gap-4 px-4 pb-5 sm:pl-13">
          <StepForm step={step} onDone={onDone} onStay={onStay} />
          <div className="flex flex-wrap items-center gap-x-4">
            {(done || step.key === 'statement' || step.key === 'investments') && (
              <Link to={screen.to} className="inline-flex h-11 items-center text-sm font-medium text-primary underline-offset-4 hover:underline">
                {screen.label}
              </Link>
            )}
            {!done && (
              <Button
                variant="ghost"
                className="-ml-3 h-11 px-3 text-muted-foreground"
                disabled={skip.isPending}
                onClick={() => skip.mutate({ key: step.key, skip: step.state === 'todo' }, { onSuccess: onDone })}
              >
                {step.state === 'todo' ? 'Não uso, pular' : 'Quero este passo'}
              </Button>
            )}
          </div>
          </div>
        </div>
      )}
    </li>
  )
}

/** Contas e aulas são várias: depois de salvar uma, o passo continua aberto. */
function StepForm({ step, onDone, onStay }: Pick<RowProps, 'step' | 'onDone' | 'onStay'>) {
  const done = step.state === 'done'
  switch (step.key) {
    case 'routine':
      return done ? null : <RoutineStep onDone={onDone} />
    case 'income':
      return done ? null : <IncomeStep onDone={onDone} />
    case 'reserve':
      return done ? null : <ReserveStep onDone={onDone} />
    case 'bills':
      return <BillsStep onSaved={onStay} />
    case 'classes':
      return <ClassesStep onSaved={onStay} />
    case 'statement':
      return <p className="text-sm text-muted-foreground">No app do banco, exporte a fatura em CSV ou Excel e traga o arquivo.</p>
    case 'investments':
      return (
        <p className="text-sm text-muted-foreground">Nome, quanto tem hoje e quanto rende, como 100% do CDI. A previdência da empresa também entra.</p>
      )
  }
}
