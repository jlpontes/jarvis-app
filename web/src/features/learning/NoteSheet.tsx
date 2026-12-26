import { useState, type FormEvent } from 'react'
import { ApiError, type Note, type NoteKind } from '@/api/client'
import { ConfirmButton } from '@/components/ConfirmButton'
import { FormSheet } from '@/components/FormSheet'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select } from '@/components/ui/select'
import { Textarea } from '@/components/ui/textarea'
import { useLearningAction } from './useLearning'

type Props = { target: Note | 'new' | null; onClose: () => void }

export function NoteSheet({ target, onClose }: Props) {
  const note = target === 'new' ? null : target
  return (
    <FormSheet
      open={target !== null}
      onClose={onClose}
      title={note ? 'Editar anotação' : 'Nova anotação'}
      description="Só a ideia, com as suas palavras. Nada da empresa, nenhuma senha."
    >
      <NoteForm key={note?.id ?? 'new'} note={note} onClose={onClose} />
    </FormSheet>
  )
}

function NoteForm({ note, onClose }: { note: Note | null; onClose: () => void }) {
  const [kind, setKind] = useState<NoteKind>(note?.kind ?? 'insight')
  const [title, setTitle] = useState(note?.title ?? '')
  const [body, setBody] = useState(note?.body ?? '')
  const [tags, setTags] = useState(note?.tags.join(', ') ?? '')
  const [recall, setRecall] = useState(note ? note.next_recall !== null : true)
  const [checked, setChecked] = useState(false)
  const save = useLearningAction('/api/aprendizado/salvar')
  const remove = useLearningAction('/api/aprendizado/remover')
  const refused = save.error instanceof ApiError && save.error.message.includes('diário é pessoal')

  const submit = (event: FormEvent) => {
    event.preventDefault()
    save.mutate(
      { id: note?.id ?? null, kind, title, body, tags: tags.split(','), recall, checked },
      { onSuccess: onClose },
    )
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-5">
      <div className="flex flex-col gap-2">
        <Label htmlFor="note-title">Em uma frase</Label>
        <Input id="note-title" value={title} maxLength={160} required onChange={(e) => setTitle(e.target.value)} className="h-11" />
      </div>
      <div className="flex flex-col gap-2">
        <Label htmlFor="note-body">Detalhes (opcional)</Label>
        <Textarea id="note-body" value={body} maxLength={20000} onChange={(e) => setBody(e.target.value)} className="max-h-72 min-h-32" />
      </div>
      <div className="grid grid-cols-2 gap-3">
        <div className="flex min-w-0 flex-col gap-2">
          <Label htmlFor="note-kind">Tipo</Label>
          <Select id="note-kind" value={kind} onChange={(e) => setKind(e.target.value as NoteKind)}>
            <option value="insight">Aprendizado</option>
            <option value="guide">Passo a passo</option>
          </Select>
        </div>
        <div className="flex min-w-0 flex-col gap-2">
          <Label htmlFor="note-tags">Assuntos</Label>
          <Input id="note-tags" value={tags} placeholder="sql, python" onChange={(e) => setTags(e.target.value)} className="h-11" />
        </div>
      </div>
      <Label className="flex min-h-11 items-center gap-3 font-normal">
        <Checkbox checked={recall} onCheckedChange={(value) => setRecall(value === true)} className="size-5" />
        Trazer de volta de tempos em tempos
      </Label>
      {save.error && (
        <div role="alert" className="flex flex-col gap-3 rounded-[var(--radius)] border border-destructive/30 p-4 text-sm">
          <p>{save.error.message}</p>
          {refused && (
            <Label className="flex items-center gap-3 font-normal">
              <Checkbox checked={checked} onCheckedChange={(value) => setChecked(value === true)} className="size-5" />
              Conferi: não é dado da empresa nem segredo
            </Label>
          )}
        </div>
      )}
      <div className="flex flex-col-reverse gap-2 pt-2 sm:flex-row sm:justify-between">
        {note && (
          <ConfirmButton label="Apagar" title={`Apagar “${note.title}”?`} onConfirm={() => remove.mutate({ id: note.id }, { onSuccess: onClose })}>
            A anotação some de vez.
          </ConfirmButton>
        )}
        <Button type="submit" className="h-11 sm:ml-auto sm:h-10 sm:px-6" disabled={save.isPending || remove.isPending || !title.trim()}>
          Salvar
        </Button>
      </div>
    </form>
  )
}
