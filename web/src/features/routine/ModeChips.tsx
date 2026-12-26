import { useEffect, useRef } from 'react'
import type { DayPlan } from '@/api/client'
import { cn } from '@/lib/utils'
import { useChooseMode, useRoutineConfig } from './useRoutine'

/** O modo do dia: um toque troca. */
export function ModeChips({ plan }: { plan: DayPlan }) {
  const config = useRoutineConfig()
  const choose = useChooseMode(plan.date)
  const chosen = plan.mode_source === 'chosen'
  const row = useRef<HTMLFieldSetElement>(null)
  const modes = config.data?.modes

  // No celular a fila rola: o modo que vale precisa estar à vista.
  useEffect(() => {
    if (!modes || !row.current) return
    const active = row.current.children[modes.findIndex((mode) => mode.id === plan.mode_id)]
    if (!active) return
    const [box, chip] = [row.current.getBoundingClientRect(), active.getBoundingClientRect()]
    row.current.scrollBy({ left: chip.left + chip.width / 2 - (box.left + box.width / 2) })
  }, [modes, plan.mode_id])

  return (
    <div className="flex min-w-0 flex-col gap-1.5">
      <fieldset ref={row} aria-label="Modo do dia" className="-mx-4 flex min-w-0 gap-2 overflow-x-auto px-4 py-1 [scrollbar-width:none] md:mx-0 md:flex-wrap md:px-0">
        {modes?.map((mode) => {
          const active = mode.id === plan.mode_id
          return (
            <button
              key={mode.id}
              type="button"
              aria-pressed={active}
              disabled={choose.isPending}
              onClick={() => !active && choose.mutate(mode.id)}
              className={cn(
                'h-10 shrink-0 rounded-full border px-4 text-sm font-medium text-muted-foreground transition-colors hover:text-foreground',
                active && 'border-primary bg-primary text-primary-foreground hover:text-primary-foreground',
              )}
            >
              {mode.name}
            </button>
          )
        })}
      </fieldset>
      {(chosen || plan.mode_label) && (
        <p className="text-xs text-muted-foreground">
          {chosen ? (
            <>
              Escolhido por você ·{' '}
              <button
                type="button"
                className="rounded-sm py-1 font-medium text-primary underline-offset-4 hover:underline"
                onClick={() => choose.mutate(null)}
              >
                voltar ao automático
              </button>
            </>
          ) : (
            plan.mode_label
          )}
        </p>
      )}
    </div>
  )
}
