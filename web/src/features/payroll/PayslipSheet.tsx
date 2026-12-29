import { useQuery } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { readPayslip, type PayrollTerms, type Payslip } from '@/api/client'
import { FormSheet } from '@/components/FormSheet'
import { ErrorState, LoadingRows } from '@/components/StatusViews'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { isPdf } from '@/features/cards/incoming'
import { useInboxFile } from '@/features/cards/useInboxFile'
import { formatMonth, todayISO } from '@/lib/dates'
import { centsToInput, formatCents } from '@/lib/money'
import { shrink } from '@/lib/photo'
import { argsOf, draftFrom, isReady } from './terms'
import { Check, NetPreview, TermsFields } from './TermsForm'
import { useSavePayslip } from './usePayroll'

/** Uma foto de lado é girada até dar para ler, como nos comprovantes. */
async function read(file: File): Promise<Payslip> {
  if (isPdf(file)) return readPayslip(file)
  for (let turns = 0; ; turns++) {
    const slip = await readPayslip((await shrink(file, turns)).blob)
    if (!slip.sideways) return slip
    if (turns === 3) throw new Error('Não consegui ler esta foto. Tente de novo, com o holerite reto e inteiro.')
  }
}

type Props = {
  file: File | null
  terms: PayrollTerms | null
  ready: boolean // o combinado de hoje já chegou: ele completa o que o holerite não diz
  onClose: () => void
  onSaved: (month: string) => void
}

/** O holerite lido, para conferir antes de guardar. */
export function PayslipSheet({ file, terms, ready, onClose, onSaved }: Props) {
  const slip = useQuery({
    enabled: file !== null,
    queryKey: ['holerite', file?.name, file?.size, file?.lastModified],
    queryFn: () => read(file as File),
    gcTime: 0, // o conteúdo do holerite não fica guardado na tela
    staleTime: Infinity,
    retry: false,
  })
  return (
    <FormSheet open={file !== null} onClose={onClose} title="Conferir o holerite" description={file?.name ?? ''}>
      {(slip.isPending || !ready) && !slip.isError && <LoadingRows label="Lendo o holerite aqui no computador…" />}
      {slip.isError && <ErrorState message={slip.error.message} onRetry={() => void slip.refetch()} />}
      {file && slip.data && ready && <PayslipForm file={file} slip={slip.data} terms={terms} onSaved={onSaved} />}
    </FormSheet>
  )
}

type FormProps = { file: File; slip: Payslip; terms: PayrollTerms | null; onSaved: Props['onSaved'] }

function PayslipForm({ file, slip, terms, onSaved }: FormProps) {
  const [draft, setDraft] = useState(() => draftFrom(slip, terms))
  const [month, setMonth] = useState(slip.month ?? todayISO().slice(0, 7))
  const received = slip.usual ? slip.received_cents : null
  const [note, setNote] = useState(true)
  const save = useSavePayslip()
  const inbox = useInboxFile()

  const submit = (event: FormEvent) => {
    event.preventDefault()
    save.mutate(
      { ...argsOf(draft), from_month: month, month, actual: note && received ? centsToInput(received) : null },
      {
        onSuccess: () => {
          inbox.putAway(file)
          onSaved(month)
        },
      },
    )
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-5">
      <Read slip={slip} />
      <TermsFields draft={draft} onChange={setDraft} />
      {!slip.weekly_hours && !draft.weekly && <p className="-mt-2 text-sm">O holerite não diz as horas do contrato: escolha acima.</p>}
      <NetPreview draft={draft} />
      <div className="flex min-w-0 flex-col gap-2">
        <Label htmlFor="slip-month">Mês do holerite</Label>
        <Input id="slip-month" type="month" required value={month} onChange={(e) => setMonth(e.target.value)} className="h-11 tabular-nums" />
        <p className="text-xs text-muted-foreground">O combinado acima passa a valer deste mês em diante.</p>
      </div>
      {received ? (
        <Check
          checked={note}
          onChange={setNote}
          label={`Anotar que caíram ${formatCents(received)} em ${month ? formatMonth(month) : 'este mês'}`}
          hint={slip.advance_cents ? `O líquido e o adiantamento de ${formatCents(slip.advance_cents)}, que você já recebeu.` : 'É o líquido do holerite.'}
        />
      ) : (
        !slip.usual && (
          <p className="text-sm text-muted-foreground">
            Este holerite tem férias, 13º ou bônus, então não anoto o valor dele como um mês comum. Confira a previdência e os outros descontos.
          </p>
        )
      )}
      <Button type="submit" className="h-11" disabled={save.isPending || !isReady(draft) || !month}>
        Guardar o salário
      </Button>
    </form>
  )
}

/** Linha por linha, como está no papel, com a prova de que as somas fecham. */
function Read({ slip }: { slip: Payslip }) {
  return (
    <div className="rounded-[var(--radius)] border bg-card">
      <p className="px-4 pt-3 text-sm font-medium">{slip.checked ? 'As linhas somam o líquido do holerite.' : 'As somas não fecharam: alguma linha pode ter sido mal lida. Compare com o papel.'}</p>
      <ul aria-label="Linhas do holerite" className="divide-y px-4 py-1 text-sm">
        {slip.lines.map((line, i) => (
          <li key={i} className="flex justify-between gap-3 py-2">
            <span className="min-w-0 break-words">{line.name}</span>
            <span className="shrink-0 tabular-nums">{formatCents(line.amount_cents)}</span>
          </li>
        ))}
        {slip.net_cents !== null && (
          <li className="flex justify-between gap-3 py-2 font-medium">
            <span>Líquido</span>
            <span className="shrink-0 tabular-nums">{formatCents(slip.net_cents)}</span>
          </li>
        )}
      </ul>
    </div>
  )
}
