import { Lightbulb } from 'lucide-react'
import { useState } from 'react'
import type { Note } from '@/api/client'
import { Button } from '@/components/ui/button'
import { formatDue, todayISO } from '@/lib/dates'
import { useLearningAction, useRecall } from './useLearning'

/** Algo que a pessoa aprendeu volta em intervalos crescentes, uma nota por dia. */
export function RecallCard() {
  const recall = useRecall()
  return recall.data ? <Recall key={recall.data.id} note={recall.data} /> : null
}

function Recall({ note }: { note: Note }) {
  const [open, setOpen] = useState(!note.body)
  const answer = useLearningAction('/api/aprendizado/relembrei')
  const send = (remembered: boolean) => answer.mutate({ id: note.id, remembered })
  return (
    <section aria-label="Relembrar" className="flex flex-col gap-3 rounded-2xl border bg-card p-5">
      <p className="flex items-center gap-2 text-xs font-semibold tracking-wider text-muted-foreground uppercase">
        <Lightbulb className="size-4 text-primary" aria-hidden />
        Você aprendeu · {formatDue(note.date, todayISO())}
      </p>
      <p className="text-base font-medium break-words">{note.title}</p>
      {open ? (
        <>
          {note.body && <p className="text-sm break-words whitespace-pre-wrap text-muted-foreground">{note.body}</p>}
          <div className="grid grid-cols-2 gap-2">
            <Button variant="outline" className="h-11" disabled={answer.isPending} onClick={() => send(false)}>
              Rever logo
            </Button>
            <Button className="h-11" disabled={answer.isPending} onClick={() => send(true)}>
              Eu lembrava
            </Button>
          </div>
        </>
      ) : (
        <Button variant="outline" className="h-11" onClick={() => setOpen(true)}>
          Tentar lembrar e ver
        </Button>
      )}
    </section>
  )
}
