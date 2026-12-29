import { useState, type FormEvent } from 'react'
import type { Statement } from '@/api/client'
import { FormSheet } from '@/components/FormSheet'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { centsToInput, formatCents } from '@/lib/money'
import { useFixTotal } from './useCards'

type Props = { statement: Statement | null; onClose: () => void }

/** O arquivo pode não trazer tudo: quem manda no total é o app do banco. */
export function TotalSheet({ statement, onClose }: Props) {
  return (
    <FormSheet open={statement !== null} onClose={onClose} title="Conferir com o banco" description="Digite o total que aparece no app do banco. O seu gasto não muda.">
      {statement && <TotalForm key={statement.id} statement={statement} onClose={onClose} />}
    </FormSheet>
  )
}

function TotalForm({ statement, onClose }: { statement: Statement; onClose: () => void }) {
  const [amount, setAmount] = useState(statement.checked ? centsToInput(statement.total_cents) : '') // já preenchido, confirmaria sem olhar
  const fix = useFixTotal()
  const send = (value: string | null) => fix.mutate({ id: statement.id, amount: value }, { onSuccess: onClose })
  return (
    <form
      onSubmit={(event: FormEvent) => {
        event.preventDefault()
        send(amount)
      }}
      className="flex flex-col gap-5"
    >
      <div className="flex flex-col gap-2">
        <Label htmlFor="statement-total">Total (R$)</Label>
        <Input
          id="statement-total"
          inputMode="decimal"
          autoComplete="off"
          value={amount}
          required
          onChange={(e) => setAmount(e.target.value)}
          className="h-12 text-lg tabular-nums md:text-lg"
        />
      </div>
      <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-between">
        {statement.checked && statement.total_cents !== statement.counted_cents && (
          <Button type="button" variant="outline" className="h-11 sm:h-10" disabled={fix.isPending} onClick={() => send(null)}>
            Usar a soma do arquivo, {formatCents(statement.counted_cents)}
          </Button>
        )}
        <Button type="submit" className="h-11 sm:ml-auto sm:h-10 sm:px-6" disabled={fix.isPending || !amount.trim()}>
          Salvar
        </Button>
      </div>
    </form>
  )
}
