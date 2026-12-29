import { Trash2 } from 'lucide-react'
import { useCallback, useRef, useState, type FormEvent } from 'react'
import type { Receipt, Transaction, TransactionKind } from '@/api/client'
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from '@/components/ui/alert-dialog'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from '@/components/ui/sheet'
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group'
import { todayISO } from '@/lib/dates'
import { centsToInput, formatCents } from '@/lib/money'
import { useMediaQuery } from '@/lib/useMediaQuery'
import { cn } from '@/lib/utils'
import { useInboxFile } from '@/features/cards/useInboxFile'
import { ReceiptReader } from './ReceiptReader'
import { useAddTransaction, useCategories, useEditTransaction, useRemoveTransaction } from './useFinance'

/** `null` = fechado, 'new' = lançamento novo, ou o lançamento em edição. */
export type SheetTarget = Transaction | 'new' | null

type Props = { target: SheetTarget; photo?: File | null; onClose: () => void; onSalary?: () => void }

export function TransactionSheet({ target, photo = null, onClose, onSalary }: Props) {
  const desktop = useMediaQuery('(min-width: 768px)')
  return (
    <Sheet open={target !== null} onOpenChange={(open) => !open && onClose()}>
      <SheetContent
        side={desktop ? 'right' : 'bottom'}
        className={cn(desktop ? 'w-full sm:max-w-md' : 'max-h-[90dvh] rounded-t-2xl pb-[env(safe-area-inset-bottom)]')}
      >
        <SheetHeader className="px-5 pt-5">
          <SheetTitle className="text-base font-semibold">
            {target === 'new' ? 'Novo lançamento' : 'Editar lançamento'}
          </SheetTitle>
          <SheetDescription className="sr-only">Valor, descrição, categoria e data.</SheetDescription>
        </SheetHeader>
        {target && (
          <TransactionForm key={target === 'new' ? 'new' : target.id} item={target === 'new' ? null : target} photo={photo} onClose={onClose} onSalary={onSalary} />
        )}
      </SheetContent>
    </Sheet>
  )
}

type FormProps = { item: Transaction | null; photo: File | null; onClose: () => void; onSalary?: () => void }

function TransactionForm({ item, photo, onClose, onSalary }: FormProps) {
  const [kind, setKind] = useState<TransactionKind>(item?.kind ?? 'expense')
  const [amount, setAmount] = useState(item ? centsToInput(item.amount_cents) : '')
  const [description, setDescription] = useState(item?.description ?? '')
  const [category, setCategory] = useState(item?.category ?? '')
  const [date, setDate] = useState(item?.date ?? todayISO())
  const categories = useCategories()
  const add = useAddTransaction()
  const edit = useEditTransaction()
  const remove = useRemoveTransaction()
  const inbox = useInboxFile()
  const busy = add.isPending || edit.isPending || remove.isPending

  // O que a pessoa escreveu: a leitura demora alguns segundos e não passa por cima.
  const typed = useRef(new Set<string>())
  const byHand = (field: string, set: (value: string) => void) => (value: string) => {
    if (value) typed.current.add(field)
    else typed.current.delete(field)
    set(value)
  }

  // Só o que foi lido entra; o resto fica como a pessoa deixou.
  const fill = useCallback((read: Receipt) => {
    const free = (field: string) => !typed.current.has(field)
    if (free('kind')) setKind(read.kind)
    if (read.amount_cents !== null && free('amount')) setAmount(centsToInput(read.amount_cents))
    if (read.description !== null && free('description')) setDescription(read.description)
    if (read.category !== null && free('category')) setCategory(read.category)
    if (read.date !== null && free('date')) setDate(read.date)
  }, [])

  const submit = (event: FormEvent) => {
    event.preventDefault()
    // O texto do valor vai como foi digitado ("1.234,56"): quem interpreta é o servidor.
    const values = { kind, amount, description, date }
    const chosen = category.trim()
    // Só fecha se der certo: com erro, nada do que foi digitado se perde.
    if (item) edit.mutate({ id: item.id, ...values, category: chosen || 'outros' }, { onSuccess: onClose })
    else
      add.mutate(
        { ...values, category: chosen || null },
        {
          onSuccess: () => {
            if (photo) inbox.putAway(photo)
            onClose()
          },
        },
      )
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-5 overflow-y-auto px-5 pb-5">
      {!item && <ReceiptReader file={photo} onRead={fill} />}
      <ToggleGroup
        type="single"
        variant="outline"
        spacing={0}
        value={kind}
        onValueChange={(value) => value && byHand('kind', (next) => setKind(next as TransactionKind))(value)}
        className="w-full"
        aria-label="Tipo"
      >
        <ToggleGroupItem value="expense" className="h-10 flex-1 data-[state=on]:bg-accent data-[state=on]:text-accent-foreground">
          Gasto
        </ToggleGroupItem>
        <ToggleGroupItem value="income" className="h-10 flex-1 data-[state=on]:bg-accent data-[state=on]:text-accent-foreground">
          Receita
        </ToggleGroupItem>
      </ToggleGroup>
      {!item && kind === 'income' && onSalary && (
        <div className="flex items-center justify-between gap-3 rounded-[var(--radius)] border p-3 text-sm">
          <span>
            É o salário de todo mês?
            <span className="mt-0.5 block text-xs text-muted-foreground">O Jarvis calcula o líquido do bruto, com horas e descontos.</span>
          </span>
          <Button type="button" variant="outline" className="h-11 shrink-0" onClick={onSalary}>
            Configurar
          </Button>
        </div>
      )}

      <div className="flex flex-col gap-2">
        <Label htmlFor="tx-amount">Valor (R$)</Label>
        <Input
          id="tx-amount"
          inputMode="decimal"
          autoComplete="off"
          placeholder="0,00"
          value={amount}
          onChange={(e) => byHand('amount', setAmount)(e.target.value)}
          className="h-12 text-lg tabular-nums md:text-lg"
          required
        />
      </div>
      <div className="flex flex-col gap-2">
        <Label htmlFor="tx-description">Descrição</Label>
        <Input id="tx-description" value={description} maxLength={200} onChange={(e) => byHand('description', setDescription)(e.target.value)} className="h-11" required />
      </div>
      <div className="grid grid-cols-2 gap-3">
        <div className="flex min-w-0 flex-col gap-2">
          <Label htmlFor="tx-category">Categoria</Label>
          <Input
            id="tx-category"
            list="tx-categories"
            placeholder={item ? 'outros' : 'automática'}
            autoComplete="off"
            value={category}
            maxLength={40}
            onChange={(e) => byHand('category', setCategory)(e.target.value)}
            className="h-11"
          />
          <datalist id="tx-categories">
            {categories.data?.map((name) => <option key={name} value={name}>{name}</option>)}
          </datalist>
        </div>
        <div className="flex min-w-0 flex-col gap-2">
          <Label htmlFor="tx-date">Data</Label>
          <Input id="tx-date" type="date" value={date} onChange={(e) => byHand('date', setDate)(e.target.value)} className="h-11 tabular-nums" required />
        </div>
      </div>

      <div className="flex flex-col-reverse gap-2 pt-2 sm:flex-row sm:justify-between">
        {item && (
          <AlertDialog>
            <AlertDialogTrigger asChild>
              <Button type="button" variant="destructive" className="h-11 gap-2 sm:h-10" disabled={busy}>
                <Trash2 aria-hidden />
                Remover
              </Button>
            </AlertDialogTrigger>
            <AlertDialogContent>
              <AlertDialogHeader>
                <AlertDialogTitle>Remover este lançamento?</AlertDialogTitle>
                <AlertDialogDescription>
                  “{item.description}”, {formatCents(item.amount_cents)}. Não dá para desfazer.
                </AlertDialogDescription>
              </AlertDialogHeader>
              <AlertDialogFooter>
                <AlertDialogCancel>Cancelar</AlertDialogCancel>
                <AlertDialogAction variant="destructive" onClick={() => remove.mutate(item.id, { onSuccess: onClose })}>
                  Remover
                </AlertDialogAction>
              </AlertDialogFooter>
            </AlertDialogContent>
          </AlertDialog>
        )}
        <Button type="submit" className="h-11 sm:ml-auto sm:h-10 sm:px-6" disabled={busy || !amount.trim() || !description.trim()}>
          Salvar
        </Button>
      </div>
    </form>
  )
}
