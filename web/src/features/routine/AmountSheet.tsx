import { useState, type FormEvent } from 'react'
import type { DayItem } from '@/api/client'
import { FormSheet } from '@/components/FormSheet'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { formatAmount } from './day'
import { useCorrect } from './useRoutine'

type Props = { item: DayItem | null; date: string; onClose: () => void }

/** A quantidade exata de um hábito no dia. */
export function AmountSheet({ item, date, onClose }: Props) {
  return (
    <FormSheet
      open={item !== null}
      onClose={onClose}
      title={item?.title ?? ''}
      description="Quanto você fez neste dia, no total."
    >
      {item && <AmountForm key={item.habit_id} item={item} date={date} onClose={onClose} />}
    </FormSheet>
  )
}

function AmountForm({ item, date, onClose }: { item: DayItem; date: string; onClose: () => void }) {
  const [amount, setAmount] = useState(String(item.amount || item.target || ''))
  const correct = useCorrect()
  const shortcuts = [...new Set([item.min_target, item.target])].filter((n) => n !== null)

  const submit = (event: FormEvent) => {
    event.preventDefault()
    correct.mutate({ habit: String(item.habit_id), date, amount: Number(amount) }, { onSuccess: onClose })
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-5">
      <div className="flex flex-col gap-2">
        <Label htmlFor="habit-amount">{item.unit === 'pages' ? 'Páginas' : 'Minutos'}</Label>
        <Input
          id="habit-amount"
          type="number"
          inputMode="numeric"
          min={0}
          max={1440}
          step={1}
          required
          value={amount}
          onChange={(e) => setAmount(e.target.value)}
          className="h-14 text-lg tabular-nums md:text-lg"
        />
        <div className="flex flex-wrap gap-2">
          {shortcuts.map((n) => (
            <Button key={n} type="button" variant="outline" size="sm" className="h-9" onClick={() => setAmount(String(n))}>
              {n === item.target ? 'Meta' : 'Mínimo'}: {formatAmount(n, item.unit)}
            </Button>
          ))}
          <Button type="button" variant="outline" size="sm" className="h-9" onClick={() => setAmount(String(Number(amount) + 10))}>
            +10
          </Button>
        </div>
      </div>
      <Button type="submit" className="h-11" disabled={correct.isPending || amount === ''}>
        Salvar
      </Button>
    </form>
  )
}
