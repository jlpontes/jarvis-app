/* oxlint-disable jsx-a11y/prefer-tag-over-role -- a lista é um combobox ARIA: o foco fica no campo e não existe tag nativa para isso */
import { useQuery } from '@tanstack/react-query'
import { ChartNoAxesColumn, Search, Sparkles, type LucideIcon } from 'lucide-react'
import { Dialog } from 'radix-ui'
import { useDeferredValue, useEffect, useRef, useState, type KeyboardEvent } from 'react'
import { useNavigate } from 'react-router'
import { call, type Hit } from '@/api/client'
import { useDock } from '@/features/assistant/dock'
import { useAsk, useAssistant } from '@/features/assistant/useAssistant'
import { formatDue, todayISO } from '@/lib/dates'
import { formatCents } from '@/lib/money'
import { cn } from '@/lib/utils'
import { ACTIONS, HIT_KIND, PAGES, hitLink, matchCommands, notAmong } from './commands'

type Item = { key: string; label: string; detail?: string; aside?: string; muted?: boolean; icon: LucideIcon; run: () => void }
type Group = { title: string; items: Item[] }

type Props = { open: boolean; onOpenChange: (open: boolean) => void }

/** ⌘K: abre telas, faz o que é rápido, procura em tudo e, no que sobrar, pergunta ao Jarvis. */
export function Palette({ open, onOpenChange }: Props) {
  useEffect(() => {
    const onKey = (event: globalThis.KeyboardEvent) => {
      if (event.key.toLowerCase() === 'k' && (event.metaKey || event.ctrlKey) && !event.shiftKey) {
        event.preventDefault()
        onOpenChange(!open)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, onOpenChange])

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-black/30 duration-150 supports-backdrop-filter:backdrop-blur-xs data-open:animate-in data-open:fade-in-0 data-closed:animate-out data-closed:fade-out-0" />
        <Dialog.Content
          aria-describedby={undefined}
          className="fixed inset-x-3 top-[max(0.75rem,env(safe-area-inset-top))] z-50 mx-auto flex max-h-[min(32rem,70dvh)] max-w-xl flex-col overflow-hidden rounded-2xl border bg-popover text-popover-foreground shadow-2xl outline-none duration-150 data-open:animate-in data-open:fade-in-0 data-open:zoom-in-[0.98] data-closed:animate-out data-closed:fade-out-0 motion-reduce:animate-none md:top-[14vh]"
        >
          <Dialog.Title className="sr-only">Procurar ou pedir</Dialog.Title>
          <Body onClose={() => onOpenChange(false)} />
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  )
}

function useSearch(text: string) {
  return useQuery({
    queryKey: ['busca', text],
    queryFn: async () => (await call('/api/busca/tudo', { text })).data,
    enabled: text.length >= 2,
    // A lista não pisca enquanto a pessoa digita, mas não sobra de uma busca apagada.
    placeholderData: (previous) => (text.length >= 2 ? previous : undefined),
  })
}

/** Pelo sentido, e só quando a pessoa para de digitar: cada busca destas custa um décimo de segundo de processador. */
function useAlike(typed: string): Hit[] {
  const [text, setText] = useState(typed)
  useEffect(() => {
    const timer = setTimeout(() => setText(typed), 350)
    return () => clearTimeout(timer)
  }, [typed])
  const settled = text.length >= 3 && text === typed
  const { data } = useQuery({
    queryKey: ['busca', 'sentido', text],
    queryFn: async () => (await call('/api/busca/sentido', { text })).data,
    enabled: settled,
  })
  return (settled && data) || [] // nunca o achado de um texto que já mudou
}

function Body({ onClose }: { onClose: () => void }) {
  const [text, setText] = useState('')
  const [chosen, setChosen] = useState(0)
  const navigate = useNavigate()
  const ask = useAsk()
  const dock = useDock()
  const canAsk = useAssistant().data?.enabled === true
  const typed = text.trim()
  const hits = useSearch(useDeferredValue(typed)).data ?? []
  const alike = notAmong(useAlike(typed), hits)
  const spent = hits.some((hit) => hit.kind === 'money' && (hit.amount_cents ?? 0) < 0)
  const list = useRef<HTMLDivElement>(null)

  const go = (to: string) => {
    onClose()
    void navigate(to)
  }
  const command = ({ label, to, icon }: (typeof PAGES)[number]): Item => ({ key: to, label, icon, run: () => go(to) })
  const sum: Item = {
    key: 'sum',
    label: `Quanto gastei com “${typed}”`,
    detail: 'O total, mês a mês',
    icon: ChartNoAxesColumn,
    run: () => go(`/gastos?texto=${encodeURIComponent(typed.slice(0, 100))}`),
  }
  const groups: Group[] = [
    { title: typed ? 'Ações' : 'Fazer agora', items: matchCommands(ACTIONS, typed).map(command) },
    { title: 'Ir para', items: matchCommands(PAGES, typed).map(command) },
    { title: 'Encontrado', items: typed.length >= 2 ? [...hits.map((hit, i) => hitItem(hit, i, go)), ...(spent ? [sum] : [])] : [] },
    {
      title: 'Jarvis',
      items:
        typed && canAsk
          ? [
              {
                key: 'jarvis',
                label: `Pedir ao Jarvis: “${typed}”`,
                icon: Sparkles,
                run: () => {
                  ask.mutate({ text: typed, spoken: false })
                  onClose()
                  dock.show()
                },
              },
            ]
          : [],
    },
    // Por último: chega depois, e não pode trocar o que o Enter faz.
    { title: 'Parecido', items: typed.length >= 3 ? alike.map((hit, i) => hitItem(hit, i, go)) : [] },
  ].filter((group) => group.items.length > 0)
  const items = groups.flatMap((group) => group.items)
  const active = Math.min(chosen, items.length - 1)

  const choose = (index: number) => {
    setChosen(index)
    list.current?.querySelector(`#palette-${index}`)?.scrollIntoView({ block: 'nearest' })
  }
  const onKeyDown = (event: KeyboardEvent) => {
    if (event.nativeEvent.isComposing || items.length === 0) return
    if (event.key === 'ArrowDown') choose((active + 1) % items.length)
    else if (event.key === 'ArrowUp') choose((active - 1 + items.length) % items.length)
    else if (event.key === 'Enter') items[active].run()
    else return
    event.preventDefault()
  }

  let index = -1
  return (
    <>
      <div className="flex items-center gap-3 border-b px-4">
        <Search className="size-5 shrink-0 text-muted-foreground" aria-hidden />
        <input
          role="combobox"
          aria-label="Procurar ou pedir"
          aria-expanded
          aria-controls="palette-list"
          aria-activedescendant={active >= 0 ? `palette-${active}` : undefined}
          value={text}
          onChange={(e) => {
            setText(e.target.value)
            setChosen(0)
          }}
          onKeyDown={onKeyDown}
          placeholder="Procurar ou pedir…"
          autoComplete="off"
          enterKeyHint="go"
          maxLength={2000}
          className="h-14 min-w-0 flex-1 bg-transparent text-base outline-none placeholder:text-muted-foreground"
        />
        <Dialog.Close className="rounded-md border px-1.5 py-0.5 text-xs text-muted-foreground hover:text-foreground">
          <span aria-hidden className="hidden md:inline">esc</span>
          <span className="md:sr-only">Fechar</span>
        </Dialog.Close>
      </div>
      <div ref={list} id="palette-list" role="listbox" aria-label="Resultados" className="overflow-y-auto overscroll-contain p-2">
        {items.length === 0 && <p className="px-3 py-6 text-center text-sm text-muted-foreground">Nada com essas palavras.</p>}
        {groups.map((group) => (
          <div key={group.title} role="group" aria-label={group.title} className="not-first:mt-2">
            <p aria-hidden className="px-3 pt-1 pb-1 text-xs font-medium text-muted-foreground">
              {group.title}
            </p>
            {group.items.map((item) => {
              index += 1
              return <Row key={item.key} item={item} index={index} active={index === active} onHover={setChosen} />
            })}
          </div>
        ))}
      </div>
    </>
  )
}

function hitItem(hit: Hit, index: number, go: (to: string) => void): Item {
  const { label, icon } = HIT_KIND[hit.kind]
  const when = hit.date && formatDue(hit.date, todayISO(), hit.time)
  return {
    key: `${hit.kind}-${hit.id ?? index}`,
    label: hit.title,
    detail: [label, hit.done && 'concluída', hit.detail, when].filter(Boolean).join(' · '),
    aside: hit.amount_cents == null ? undefined : formatCents(hit.amount_cents),
    muted: hit.done,
    icon,
    run: () => go(hitLink(hit)),
  }
}

type RowProps = { item: Item; index: number; active: boolean; onHover: (index: number) => void }

function Row({ item, index, active, onHover }: RowProps) {
  const { icon: Icon } = item
  return (
    // O foco fica no campo; as setas e o mouse só mudam qual está escolhido.
    <button
      type="button"
      id={`palette-${index}`}
      role="option"
      aria-selected={active}
      tabIndex={-1}
      onMouseMove={() => !active && onHover(index)}
      onMouseDown={(event) => event.preventDefault()}
      onClick={item.run}
      className={cn('flex min-h-11 w-full items-center gap-3 rounded-lg px-3 py-2 text-left', active && 'bg-accent text-accent-foreground')}
    >
      <Icon className={cn('size-[18px] shrink-0', !active && 'text-muted-foreground')} aria-hidden />
      <span className="min-w-0 flex-1">
        <span className={cn('block truncate text-sm', item.muted && 'line-through decoration-muted-foreground/50')}>{item.label}</span>
        {item.detail && <span className={cn('block truncate text-xs', !active && 'text-muted-foreground')}>{item.detail}</span>}
      </span>
      {item.aside && <span className="shrink-0 text-sm tabular-nums">{item.aside}</span>}
    </button>
  )
}
