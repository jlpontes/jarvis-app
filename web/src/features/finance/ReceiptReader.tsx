import { Camera } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import type { Receipt } from '@/api/client'
import { Button } from '@/components/ui/button'
import { useAssistant } from '@/features/assistant/useAssistant'
import type { Photo } from '@/lib/photo'
import { cn } from '@/lib/utils'
import { useReceipt } from './useReceipt'

/** O que não deu para ler, em português: "valor e data". */
function missing({ amount_cents, description, date }: Receipt): string {
  const names = [amount_cents === null && 'o valor', description === null && 'o lugar', date === null && 'a data'].filter(Boolean)
  return names.length > 1 ? `${names.slice(0, -1).join(', ')} e ${names[names.length - 1]}` : names.join('')
}

type Props = {
  /** Uma foto que já veio de fora: colada, arrastada ou da Conversa. */
  file: File | null
  onRead: (receipt: Receipt) => void
}

/** Preenche o formulário a partir de uma foto, que fica à vista para conferir. */
export function ReceiptReader({ file, onRead }: Props) {
  const enabled = useAssistant().data?.enabled === true
  const [photo, setPhoto] = useState<Photo | null>(null)
  const [large, setLarge] = useState(false)
  const input = useRef<HTMLInputElement>(null)
  const started = useRef<File | null>(null)
  const { mutate, isPending, error, data } = useReceipt(setPhoto)

  useEffect(() => {
    if (!file || started.current === file) return
    started.current = file
    mutate(file, { onSuccess: onRead })
  }, [file, mutate, onRead])

  if (!enabled && !photo) return null
  const unread = data && missing(data)

  return (
    <div className="flex flex-col gap-2">
      {photo && (
        <button
          type="button"
          aria-label={large ? 'Diminuir a foto' : 'Aumentar a foto'}
          onClick={() => setLarge(!large)}
          className="overflow-hidden rounded-[var(--radius)] border bg-muted"
        >
          <img src={photo.url} alt="Comprovante enviado" className={cn('mx-auto w-full', large ? 'h-auto' : 'h-44 object-contain')} />
        </button>
      )}
      {(isPending || error || data) && (
        <output className="text-sm text-muted-foreground">
          {isPending && 'Lendo o comprovante aqui no Mac…'}
          {error && error.message}
          {data && (unread ? `Não consegui ler ${unread}. ` : '')}
          {data && 'Confira antes de salvar.'}
          {data?.repeated && (
            <span className="mt-1 block font-medium text-foreground">Já existe um lançamento assim: “{data.repeated}”.</span>
          )}
        </output>
      )}
      <Button type="button" variant="outline" className="h-11 gap-2" disabled={isPending} onClick={() => input.current?.click()}>
        <Camera className="size-[18px]" aria-hidden />
        {photo ? 'Trocar a foto' : 'Ler de um comprovante'}
      </Button>
      <input
        ref={input}
        type="file"
        accept="image/*"
        aria-label="Foto do comprovante"
        className="hidden"
        onChange={(event) => {
          const chosen = event.target.files?.[0]
          event.target.value = '' // a mesma foto pode ser escolhida de novo
          if (chosen) mutate(chosen, { onSuccess: onRead })
        }}
      />
    </div>
  )
}
