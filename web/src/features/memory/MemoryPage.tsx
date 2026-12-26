import { Search } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import type { Fact } from '@/api/client'
import { ConfirmButton } from '@/components/ConfirmButton'
import { FormSheet } from '@/components/FormSheet'
import { EmptyState, ErrorState, LoadingRows } from '@/components/StatusViews'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { plain } from '@/lib/text'
import { useLinkRequest } from '@/lib/useLinkRequest'
import { useMemory, useMemoryAction } from './useMemory'

const MANY = 8 // com menos que isso, procurar com os olhos é mais rápido

/** Tudo o que o Jarvis guardou sobre a pessoa, para ela ver, corrigir e apagar. */
export function MemoryPage() {
  const memory = useMemory()
  const [text, setText] = useState('')
  const [target, setTarget] = useState<Fact | null>(null)
  useLinkRequest((params) => setText(params.get('texto') ?? ''))
  const facts = memory.data ?? []
  const words = plain(text).split(/\s+/).filter(Boolean)
  const shown = facts.filter((fact) => words.every((word) => plain(fact.text).includes(word)))

  return (
    <section className="flex flex-col gap-6">
      <header>
        <h1 className="text-xl font-semibold tracking-tight">Memória</h1>
        <p className="mt-1 text-sm text-balance text-muted-foreground">
          O que você pediu para o Jarvis lembrar. Ele usa isto nas conversas, e nada sai deste computador.
        </p>
      </header>
      <NewFact />
      {memory.isPending && <LoadingRows />}
      {memory.isError && <ErrorState message={memory.error.message} onRetry={() => void memory.refetch()} />}
      {memory.data?.length === 0 && (
        <EmptyState title="Nada guardado ainda.">Diga ao Jarvis: “lembra que a minha vaga é a 37” ou “eu calço 42”.</EmptyState>
      )}
      {(facts.length > MANY || text) && (
        <div className="relative">
          <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden />
          <Input type="search" aria-label="Procurar na memória" placeholder="Procurar" value={text} onChange={(e) => setText(e.target.value)} className="h-11 pl-9" />
        </div>
      )}
      {facts.length > 0 && shown.length === 0 && <EmptyState title="Nada com essas palavras." />}
      {shown.length > 0 && (
        <ul aria-label="Memória" className="divide-y rounded-[var(--radius)] border bg-card">
          {shown.map((fact) => (
            <li key={fact.id}>
              <button type="button" onClick={() => setTarget(fact)} className="min-h-12 w-full px-4 py-3 text-left text-sm break-words hover:bg-muted/50">
                {fact.text}
              </button>
            </li>
          ))}
        </ul>
      )}
      <FormSheet open={target !== null} onClose={() => setTarget(null)} title="Corrigir" description="Vale a partir da próxima conversa.">
        {target && <FactForm key={target.id} fact={target} onClose={() => setTarget(null)} />}
      </FormSheet>
    </section>
  )
}

function NewFact() {
  const [text, setText] = useState('')
  const keep = useMemoryAction('/api/memoria/guardar')
  const submit = (event: FormEvent) => {
    event.preventDefault()
    keep.mutate({ text }, { onSuccess: () => setText('') })
  }
  return (
    <form onSubmit={submit} className="flex gap-3">
      <Input
        aria-label="Lembrar que"
        placeholder="Lembrar que…"
        value={text}
        maxLength={300}
        onChange={(e) => setText(e.target.value)}
        className="h-11 min-w-0 flex-1"
      />
      <Button type="submit" className="h-11 px-5" disabled={keep.isPending || !text.trim()}>
        Guardar
      </Button>
    </form>
  )
}

function FactForm({ fact, onClose }: { fact: Fact; onClose: () => void }) {
  const [text, setText] = useState(fact.text)
  const edit = useMemoryAction('/api/memoria/editar')
  const forget = useMemoryAction('/api/memoria/esquecer')
  const submit = (event: FormEvent) => {
    event.preventDefault()
    edit.mutate({ id: fact.id, text }, { onSuccess: onClose })
  }
  return (
    <form onSubmit={submit} className="flex flex-col gap-5">
      <div className="flex flex-col gap-2">
        <Label htmlFor="fact-text">O que lembrar</Label>
        <Input id="fact-text" value={text} maxLength={300} required onChange={(e) => setText(e.target.value)} className="h-11" />
      </div>
      <div className="flex flex-col-reverse gap-2 pt-2 sm:flex-row sm:justify-between">
        <ConfirmButton label="Esquecer" title="Esquecer isto?" onConfirm={() => forget.mutate({ id: fact.id }, { onSuccess: onClose })}>
          “{fact.text}” some da memória do Jarvis.
        </ConfirmButton>
        <Button type="submit" className="h-11 sm:ml-auto sm:h-10 sm:px-6" disabled={edit.isPending || forget.isPending || !text.trim()}>
          Salvar
        </Button>
      </div>
    </form>
  )
}
