import { ArrowDown, ArrowUp, Plus, SlidersHorizontal, X } from 'lucide-react'
import { useState } from 'react'
import type { Block } from '@/api/client'
import { FormSheet } from '@/components/FormSheet'
import { Button } from '@/components/ui/button'
import { BLOCKS, moved } from './order'
import { useBlocks, useSaveBlocks } from './useScreen'

/** Escolher o que mais aparece em Meu dia. Cada toque já vale; não há o que salvar. */
export function Customize() {
  const [open, setOpen] = useState(false)
  const { data: blocks } = useBlocks()
  const save = useSaveBlocks()
  if (!blocks) return null
  const chosen = blocks.flatMap((block) => BLOCKS.filter((item) => item.block === block))
  const rest = BLOCKS.filter((item) => !blocks.includes(item.block))
  const move = (block: Block, step: -1 | 1) => save.mutate(moved(blocks, block, step))

  return (
    <>
      <Button variant="ghost" className="h-11 gap-2 self-center px-4 text-muted-foreground" onClick={() => setOpen(true)}>
        <SlidersHorizontal className="size-4" aria-hidden />
        Personalizar
      </Button>
      <FormSheet open={open} onClose={() => setOpen(false)} title="Personalizar Meu dia" description="O dia e o dinheiro ficam sempre em cima. Abaixo deles, só o que você quiser.">
        <div className="flex flex-col gap-6">
          {chosen.length > 0 && (
            <div>
              <h3 className="section-title mb-2">Na tela</h3>
              <ol aria-label="Na tela" className="divide-y panel">
                {chosen.map(({ block, title }, i) => (
                  <li key={block} className="flex min-h-12 items-center pl-4">
                    <span className="min-w-0 flex-1 text-sm font-medium">{title}</span>
                    <Button variant="ghost" size="icon" className="size-11" aria-label={`Subir ${title}`} disabled={i === 0} onClick={() => move(block, -1)}>
                      <ArrowUp aria-hidden />
                    </Button>
                    <Button variant="ghost" size="icon" className="size-11" aria-label={`Descer ${title}`} disabled={i === chosen.length - 1} onClick={() => move(block, 1)}>
                      <ArrowDown aria-hidden />
                    </Button>
                    <Button variant="ghost" size="icon" className="size-11" aria-label={`Tirar ${title}`} onClick={() => save.mutate(blocks.filter((item) => item !== block))}>
                      <X aria-hidden />
                    </Button>
                  </li>
                ))}
              </ol>
            </div>
          )}
          {rest.length > 0 && (
            <div>
              <h3 className="section-title mb-2">Dá para pôr</h3>
              <ul aria-label="Dá para pôr" className="divide-y panel">
                {rest.map(({ block, title, hint }) => (
                  <li key={block}>
                    <button
                      type="button"
                      aria-label={`Pôr ${title}`}
                      onClick={() => save.mutate([...blocks, block])}
                      className="flex min-h-14 w-full items-center gap-3 py-2 pr-3.5 pl-4 text-left hover:bg-muted/50"
                    >
                      <span className="min-w-0 flex-1">
                        <span className="block text-sm font-medium">{title}</span>
                        <span className="block text-xs text-muted-foreground">{hint}</span>
                      </span>
                      <Plus className="size-4 shrink-0 text-primary" aria-hidden />
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      </FormSheet>
    </>
  )
}
