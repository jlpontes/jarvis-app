import { ChevronLeft, ChevronRight, Upload } from 'lucide-react'
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { Link, useNavigate } from 'react-router'
import type { Paycheck, Payroll } from '@/api/client'
import { FormSheet } from '@/components/FormSheet'
import { ErrorState, LoadingRows } from '@/components/StatusViews'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { clearWaiting, handOver, isPdf, waitingFile } from '@/features/cards/incoming'
import { usePlanning } from '@/features/finance/usePlanning'
import { useInvest } from '@/features/investments/useInvestments'
import { addMonths, formatMonth, todayISO } from '@/lib/dates'
import { centsToInput, formatCents } from '@/lib/money'
import { formatHours, hoursToInput } from './hours'
import { PayslipSheet } from './PayslipSheet'
import { Field, TermsForm } from './TermsForm'
import { usePayroll, useSaveMonth } from './usePayroll'

/** Do bruto ao líquido, mês a mês: as horas mudam a estimativa, e o valor real a corrige. */
export function SalaryPage() {
  const [month, setMonth] = useState(todayISO().slice(0, 7))
  const [editing, setEditing] = useState(false)
  const [slip, setSlip] = useState<File | null>(waitingFile) // um holerite que veio de outra tela
  useEffect(clearWaiting, [])
  const payroll = usePayroll(month)
  const data = payroll.data
  const check = data?.current

  return (
    <section className="flex flex-col gap-6">
      <header className="flex items-center gap-1">
        <Button asChild variant="ghost" size="icon" className="-ml-3 size-11">
          <Link to="/financas" aria-label="Voltar para Finanças">
            <ChevronLeft className="size-5" aria-hidden />
          </Link>
        </Button>
        <div className="min-w-0 flex-1">
          <h1 className="text-xl font-semibold tracking-tight">Salário</h1>
          <p aria-live="polite" className="text-sm text-muted-foreground first-letter:uppercase">
            {formatMonth(month)}
          </p>
        </div>
        <Button variant="ghost" size="icon" className="size-11" aria-label="Mês anterior" onClick={() => setMonth(addMonths(month, -1))}>
          <ChevronLeft aria-hidden />
        </Button>
        <Button variant="ghost" size="icon" className="size-11" aria-label="Próximo mês" onClick={() => setMonth(addMonths(month, 1))}>
          <ChevronRight aria-hidden />
        </Button>
      </header>

      <PayslipButton onFile={setSlip} />
      {payroll.isPending && <LoadingRows />}
      {payroll.isError && <ErrorState message={payroll.error.message} onRetry={() => void payroll.refetch()} />}
      {data && !check && (
        <>
          <p className="text-sm text-muted-foreground">Informe o que está no contrato e no holerite. O Jarvis calcula os descontos e quanto deve cair na conta.</p>
          <TermsForm terms={null} month={month} onDone={() => undefined} />
        </>
      )}
      {data && check && (
        <>
          <Net check={check} />
          <MonthForm key={savedKey(check)} check={check} />
          <Lines check={check} />
          <InFinances check={check} fixed={data.fixed_income} />
          <Pension check={check} plan={data.pension_plan} payday={data.fixed_income?.day ?? null} />
          <Block title="O combinado">
            <div className="flex items-center justify-between gap-3 rounded-[var(--radius)] border bg-card p-4 text-sm">
              <span className="min-w-0 tabular-nums">
                {formatCents(check.terms.gross_cents)} brutos, {check.terms.weekly_hours} h por semana
                <span className="block text-xs text-muted-foreground">
                  Uma hora vale {formatCents(check.hour_cents)}. {check.terms.pays_extra ? `Hora extra com ${check.terms.extra_rate}%.` : 'Banco de horas.'}
                </span>
              </span>
              <Button variant="outline" className="h-11" onClick={() => setEditing(true)}>
                Editar
              </Button>
            </div>
          </Block>
          <Paid paid={data.paid} onOpen={setMonth} />
          <FormSheet open={editing} onClose={() => setEditing(false)} title="Salário e descontos" description="Os meses anteriores à mudança continuam como estavam.">
            <TermsForm terms={check.terms} month={month} onDone={() => setEditing(false)} />
          </FormSheet>
        </>
      )}
      <PayslipSheet
        file={slip}
        terms={check?.terms ?? null}
        ready={!payroll.isPending}
        onClose={() => setSlip(null)}
        onSaved={(saved) => {
          setSlip(null)
          setMonth(saved)
        }}
      />
    </section>
  )
}

function PayslipButton({ onFile }: { onFile: (file: File) => void }) {
  const input = useRef<HTMLInputElement>(null)
  const navigate = useNavigate()
  return (
    <>
      <Button variant="outline" className="h-11 gap-2" onClick={() => input.current?.click()}>
        <Upload className="size-[18px]" aria-hidden />
        Preencher com o holerite
      </Button>
      <input
        ref={input}
        type="file"
        accept=".pdf,application/pdf,image/*"
        aria-label="Arquivo do holerite"
        className="hidden"
        onChange={(event) => {
          const file = event.target.files?.[0]
          event.target.value = ''
          if (!file) return
          if (!isPdf(file)) return onFile(file)
          handOver(file) // pode ter senha
          void navigate('/arquivo')
        }}
      />
    </>
  )
}

/** O formulário só recomeça quando o que está guardado muda, e não a cada atualização da tela: ela apagaria o que a pessoa digita. */
function savedKey({ month, expected_guessed, expected_minutes, worked_minutes, special_minutes, actual_cents }: Paycheck): string {
  return [month, expected_guessed, expected_minutes, worked_minutes, special_minutes, actual_cents].join(' ')
}

function Block({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section aria-label={title}>
      <h2 className="mb-2 text-xs font-semibold tracking-wider text-muted-foreground uppercase">{title}</h2>
      {children}
    </section>
  )
}

/** "R$ 40,00 a menos que a estimativa". */
function gapText(actual: number, estimated: number): string {
  const gap = actual - estimated
  return gap === 0 ? 'Igual à estimativa' : `${formatCents(Math.abs(gap))} ${gap > 0 ? 'a mais' : 'a menos'} que a estimativa`
}

function Net({ check }: { check: Paycheck }) {
  const real = check.actual_cents
  const outdated = check.terms.taxed && String(check.table_year) !== check.month.slice(0, 4)
  return (
    <div className="rounded-[var(--radius)] border bg-card p-4">
      <p className="text-xs text-muted-foreground">{real === null ? 'Líquido estimado' : 'Caiu na conta'}</p>
      <p className="text-2xl font-semibold tracking-tight tabular-nums">{formatCents(real ?? check.net_cents)}</p>
      <p className="mt-1 text-xs text-muted-foreground tabular-nums">
        {real === null ? 'Quem manda é o holerite: quando o valor cair, anote abaixo o real.' : `${gapText(real, check.net_cents)}, de ${formatCents(check.net_cents)}.`}
      </p>
      {outdated && (
        <p className="mt-1 text-xs text-muted-foreground">
          Usei as tabelas de INSS e imposto de {check.table_year}: o Jarvis ainda não tem as de {check.month.slice(0, 4)}.
        </p>
      )}
    </div>
  )
}

/** Um campo vazio volta ao cálculo automático. */
const filled = (value: string) => value.trim() || null

function MonthForm({ check }: { check: Paycheck }) {
  const [expected, setExpected] = useState(check.expected_guessed ? '' : hoursToInput(check.expected_minutes))
  const [worked, setWorked] = useState(check.worked_minutes === null ? '' : hoursToInput(check.worked_minutes))
  const [special, setSpecial] = useState(check.special_minutes ? hoursToInput(check.special_minutes) : '')
  const [actual, setActual] = useState(check.actual_cents === null ? '' : centsToInput(check.actual_cents))
  const save = useSaveMonth()

  const submit = (event: FormEvent) => {
    event.preventDefault()
    save.mutate({ month: check.month, expected: filled(expected), worked: filled(worked), special: filled(special), actual: filled(actual) })
  }

  const balance = check.balance_minutes
  return (
    <Block title="Este mês">
      <form onSubmit={submit} className="flex flex-col gap-4 rounded-[var(--radius)] border bg-card p-4">
        <div className="grid grid-cols-2 gap-3">
          <Field id="month-expected" label="Horas esperadas" value={expected} onChange={setExpected} placeholder={hoursToInput(check.expected_minutes)} />
          <Field id="month-worked" label="Horas feitas" value={worked} onChange={setWorked} placeholder="168:30" />
          <Field id="month-special" label="Domingo e feriado" value={special} onChange={setSpecial} placeholder="nenhuma" />
          <Field id="month-actual" label="Valor real (R$)" value={actual} onChange={setActual} placeholder="quando cair" />
        </div>
        <p className="text-xs text-muted-foreground">
          {check.worked_minutes !== null && balance !== 0 && `${formatHours(Math.abs(balance))} ${balance > 0 ? 'a mais' : 'a menos'} que o esperado. `}
          {check.expected_guessed && 'As esperadas contam de segunda a sexta, sem os feriados nacionais. '}
          As de domingo ou feriado fazem parte das horas feitas.
        </p>
        <Button type="submit" className="h-11" disabled={save.isPending}>
          Salvar o mês
        </Button>
      </form>
    </Block>
  )
}

function Lines({ check }: { check: Paycheck }) {
  return (
    <Block title="A conta">
      <ul aria-label="A conta" className="divide-y rounded-[var(--radius)] border bg-card text-sm">
        {check.lines.map((line) => (
          <li key={line.kind} className="flex justify-between gap-3 px-4 py-2.5">
            <span>{line.name}</span>
            <span className="shrink-0 tabular-nums">{formatCents(line.amount_cents)}</span>
          </li>
        ))}
        <li className="flex justify-between gap-3 px-4 py-2.5 font-medium">
          <span>Líquido estimado</span>
          <span className="shrink-0 tabular-nums">{formatCents(check.net_cents)}</span>
        </li>
      </ul>
    </Block>
  )
}

/** O salário que as Finanças usam para prever quanto sobra. Só muda com um toque da pessoa. */
function InFinances({ check, fixed }: { check: Paycheck; fixed: Payroll['fixed_income'] }) {
  const [day, setDay] = useState('')
  const add = usePlanning('/api/planejamento/nova_conta')
  const change = usePlanning('/api/planejamento/mudar_conta')
  const amount = centsToInput(check.usual_net_cents)
  if (check.usual_net_cents <= 0) return null
  if (fixed?.amount_cents === check.usual_net_cents) return null
  return (
    <Block title="Nas Finanças">
      <div className="flex flex-col gap-3 rounded-[var(--radius)] border bg-card p-4 text-sm">
        {fixed ? (
          <>
            <p className="tabular-nums">
              A receita fixa “{fixed.name}” está em {formatCents(fixed.amount_cents)}. Um mês sem extras dá {formatCents(check.usual_net_cents)}.
            </p>
            <Button variant="outline" className="h-11" disabled={change.isPending} onClick={() => change.mutate({ bill: String(fixed.id), amount })}>
              Usar {formatCents(check.usual_net_cents)} na previsão
            </Button>
          </>
        ) : (
          <form
            className="flex flex-wrap items-end gap-3"
            onSubmit={(event) => {
              event.preventDefault()
              add.mutate({ name: 'Salário', kind: 'income', amount, day: Number(day), on_card: false })
            }}
          >
            <p className="w-full tabular-nums">Para prever quanto sobra, o Jarvis precisa saber que entram {formatCents(check.usual_net_cents)} por mês.</p>
            <div className="flex w-28 flex-col gap-2">
              <Label htmlFor="pay-day">Dia que cai</Label>
              <Input id="pay-day" type="number" inputMode="numeric" min={1} max={31} required value={day} onChange={(e) => setDay(e.target.value)} className="h-11 tabular-nums" />
            </div>
            <Button type="submit" variant="outline" className="h-11 flex-1" disabled={add.isPending || !day}>
              Criar a receita fixa
            </Button>
          </form>
        )}
      </div>
    </Block>
  )
}

/** O que o holerite desconta para a previdência é o que devia entrar nela: sem isso, os juros saem errados. */
function Pension({ check, plan, payday }: { check: Paycheck; plan: Payroll['pension_plan']; payday: number | null }) {
  const save = useInvest('/api/investimentos/aporte_automatico')
  const cents = -(check.lines.find((line) => line.kind === 'pension')?.amount_cents ?? 0)
  const day = plan?.day ?? payday
  if (cents === 0 || plan?.own_cents === cents) return null
  return (
    <Block title="Na previdência">
      <div className="flex flex-col gap-3 rounded-[var(--radius)] border bg-card p-4 text-sm">
        <p className="tabular-nums">
          O salário leva {formatCents(cents)} por mês para a previdência.{' '}
          {plan === null && 'Cadastre ela nos Investimentos para acompanhar os juros.'}
          {plan && (plan.own_cents > 0 ? `Em “${plan.name}”, o aporte seu está em ${formatCents(plan.own_cents)}.` : `“${plan.name}” ainda não tem aporte automático.`)}
        </p>
        {plan && day ? (
          <Button
            variant="outline"
            className="h-11"
            disabled={save.isPending}
            onClick={() => save.mutate({ id: plan.id, own: centsToInput(cents), company: plan.company_cents ? centsToInput(plan.company_cents) : '0', day })}
          >
            Usar {formatCents(cents)}, todo dia {day}
          </Button>
        ) : (
          <Button asChild variant="outline" className="h-11">
            <Link to="/investimentos">Abrir Investimentos</Link>
          </Button>
        )}
      </div>
    </Block>
  )
}

function Paid({ paid, onOpen }: { paid: Payroll['paid']; onOpen: (month: string) => void }) {
  if (paid.length === 0) return null
  return (
    <Block title="Valores reais">
      <ul aria-label="Valores reais" className="divide-y rounded-[var(--radius)] border bg-card">
        {paid.map((item) => (
          <li key={item.month}>
            <button
              type="button"
              onClick={() => onOpen(item.month)}
              className="flex min-h-14 w-full items-center justify-between gap-3 rounded-md px-4 py-2 text-left text-sm outline-none hover:bg-muted/50 focus-visible:ring-2 focus-visible:ring-ring"
            >
              <span>
                <span className="block first-letter:uppercase">{formatMonth(item.month)}</span>
                <span className="block text-xs text-muted-foreground tabular-nums">{gapText(item.actual_cents, item.net_cents)}</span>
              </span>
              <span className="shrink-0 font-medium tabular-nums">{formatCents(item.actual_cents)}</span>
            </button>
          </li>
        ))}
      </ul>
    </Block>
  )
}
