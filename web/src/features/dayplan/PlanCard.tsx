import { Bell, ChevronDown } from 'lucide-react'
import { useState } from 'react'
import type { Slot } from '@/api/client'
import { Button } from '@/components/ui/button'
import { useToast } from '@/components/Toast'
import { useEditTask, useTasks } from '@/features/tasks/useTasks'
import { cn } from '@/lib/utils'
import { useDayPlan, useMarkPlan } from './useDayPlan'

/** Onde cabe o que falta hoje. É uma proposta: nada fica marcado sem um toque. */
export function PlanCard({ today }: { today: string }) {
  const [open, setOpen] = useState(false)
  const plan = useDayPlan(today)
  const mark = useMarkPlan()
  const slots = plan.data?.slots ?? []
  const proposed = slots.filter((slot) => slot.proposed)
  const [first] = proposed
  if (!first) return null

  return (
    <section aria-label="Plano de hoje" className="panel">
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen((value) => !value)}
        className="flex min-h-14 w-full items-center gap-3 rounded-[var(--radius)] px-4 py-2 text-left"
      >
        <span className="min-w-0 flex-1">
          <span className="block text-sm font-medium">Como encaixar o dia</span>
          <span className="block truncate text-xs text-muted-foreground tabular-nums">
            {first.start} {first.title}
            {proposed.length > 1 && ` e mais ${proposed.length - 1}`}
          </span>
        </span>
        <ChevronDown className={cn('size-4 shrink-0 text-muted-foreground transition-transform', open && 'rotate-180')} aria-hidden />
      </button>
      {open && (
        <div className="border-t px-4 py-2">
          <ol>
            {slots.map((slot) => (
              <SlotRow key={`${slot.start}-${slot.kind}-${slot.id ?? slot.title}`} slot={slot} today={today} />
            ))}
          </ol>
          {plan.data && plan.data.left.length > 0 && (
            <p className="py-2 text-xs text-muted-foreground">Fica para outro dia: {plan.data.left.join(', ')}.</p>
          )}
          <Button className="my-2 h-11 w-full" disabled={mark.isPending || plan.isPlaceholderData} onClick={() => mark.mutate({ date: today, slots })}>
            Marcar o plano
          </Button>
        </div>
      )}
    </section>
  )
}

function SlotRow({ slot, today }: { slot: Slot; today: string }) {
  const edit = useEditTask()
  const task = useTasks().data?.find((t) => slot.kind === 'task' && t.id === slot.id)
  const toast = useToast()
  const remind = () => {
    if (!task) return
    const { id, due_date, due_time } = task
    edit.mutate({ id, due_date: today, due_time: slot.start })
    // Já no toque: a linha sai do plano assim que a hora é marcada.
    toast({
      message: `Aviso hoje às ${slot.start}.`,
      action: { label: 'Desfazer', onClick: () => edit.mutate({ id, due_date, due_time }) },
    })
  }
  return (
    <li className={cn('flex min-h-11 items-center gap-3 text-sm', !slot.proposed && 'text-muted-foreground')}>
      <span className="w-11 shrink-0 tabular-nums">{slot.start}</span>
      <span aria-hidden className={cn('size-2 shrink-0 rounded-full', slot.proposed ? 'bg-primary' : 'border border-muted-foreground/50')} />
      <span className="min-w-0 flex-1 py-1 break-words">
        {slot.title}
        {slot.note && <span className="text-xs text-muted-foreground"> · {slot.note}</span>}
      </span>
      {slot.proposed && task && (
        <Button
          variant="ghost"
          className="h-11 shrink-0 gap-1.5 px-2.5 text-xs text-muted-foreground"
          disabled={edit.isPending}
          aria-label={`Avisar às ${slot.start}: ${slot.title}`}
          onClick={remind}
        >
          <Bell className="size-3.5" aria-hidden />
          Avisar
        </Button>
      )}
    </li>
  )
}
