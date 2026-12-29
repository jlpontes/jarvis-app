import { useMutation } from '@tanstack/react-query'
import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router'
import { call, type DocumentKind } from '@/api/client'
import { EmptyState, ErrorState, LoadingRows } from '@/components/StatusViews'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { clearWaiting, derived, handOver, isPdf, pageFor, waitingFile } from '@/features/cards/incoming'
import { toBase64 } from '@/features/cards/useCards'
import { useInboxFile } from '@/features/cards/useInboxFile'
import { useLinkRequest } from '@/lib/useLinkRequest'

type Kind = Exclude<DocumentKind, 'locked' | 'scan'>
type Opened = { file: File; page: File }

const PAGES: Record<Kind, string> = { payslip: '/salario', card: '/faturas', account: '/faturas', receipt: '/financas' }
const CHOICES: { kind: Kind; label: string }[] = [
  { kind: 'payslip', label: 'É um holerite' },
  { kind: 'receipt', label: 'É um comprovante' },
]

/** Um PDF chega aqui: o Jarvis tira a senha, descobre o que é e abre a tela certa. */
export function DocumentPage() {
  const navigate = useNavigate()
  const inbox = useInboxFile()
  const [file, setFile] = useState<File | null>(waitingFile)
  useEffect(clearWaiting, [])
  const [password, setPassword] = useState('')
  const [scan, setScan] = useState<Opened | null>(null)
  const started = useRef<File | null>(null)

  const send = useCallback(
    (kind: Kind, { file: opened, page }: Opened) => {
      handOver(kind === 'receipt' ? page : opened) // o comprovante é lido como foto
      void navigate(PAGES[kind], { replace: true })
    },
    [navigate],
  )
  const { mutate, isPending, error, data } = useMutation({
    mutationFn: async (args: { file: File; password: string | null }) => {
      const { data: found } = await call('/api/entrada/reconhecer', { content: await toBase64(args.file), password: args.password })
      if (found.kind === 'locked') return found.kind
      const opened = {
        file: derived(args.file, found.content, args.file.name, 'application/pdf'),
        page: derived(args.file, found.page, args.file.name.replace(/\.pdf$/i, '.png'), 'image/png'),
      }
      if (found.kind === 'scan') setScan(opened)
      else send(found.kind, opened)
      return found.kind
    },
  })

  const open = useCallback(
    (chosen: File) => {
      if (started.current === chosen) return
      started.current = chosen
      if (isPdf(chosen)) return mutate({ file: chosen, password: null })
      handOver(chosen)
      void navigate(pageFor(chosen), { replace: true })
    },
    [mutate, navigate],
  )
  useEffect(() => {
    if (file) open(file)
  }, [file, open])
  useLinkRequest((params) => {
    const name = params.get('entrada')
    if (name) inbox.open.mutate(name, { onSuccess: setFile })
  })

  const locked = data === 'locked'
  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (file) mutate({ file, password })
  }

  return (
    <section className="flex flex-col gap-6">
      <header>
        <h1 className="text-xl font-semibold tracking-tight">Abrir arquivo</h1>
        {file && <p className="mt-1 text-sm break-words text-muted-foreground">{file.name}</p>}
      </header>
      {(isPending || inbox.open.isPending) && <LoadingRows label="Lendo o arquivo…" />}
      {!file && !inbox.open.isPending && <EmptyState title="Nenhum arquivo aberto.">Envie um pelo clipe da Conversa, ou pela tela Faturas ou Salário.</EmptyState>}
      {file && (locked || (error && password)) && !isPending && (
        <form onSubmit={submit} className="flex flex-col gap-5">
          <div className="flex flex-col gap-2">
            <Label htmlFor="pdf-password">Senha do PDF</Label>
            <Input id="pdf-password" type="password" autoComplete="off" value={password} maxLength={100} onChange={(e) => setPassword(e.target.value)} className="h-11" />
            <p className="text-xs text-muted-foreground">
              Este arquivo tem senha. Em faturas, costuma ser o começo do CPF; o e-mail do banco diz qual é. O Jarvis usa a senha só para abrir e não a guarda.
            </p>
            {error && (
              <p role="alert" className="text-sm">
                {error.message}
              </p>
            )}
          </div>
          <Button type="submit" className="h-11" disabled={!password}>
            Abrir
          </Button>
        </form>
      )}
      {file && error && !password && <ErrorState message={error.message} onRetry={() => mutate({ file, password: null })} />}
      {scan && (
        <div className="flex flex-col gap-3">
          <p className="text-sm text-muted-foreground">Este PDF é uma foto, sem texto. O que ele é?</p>
          {CHOICES.map(({ kind, label }) => (
            <Button key={kind} variant="outline" className="h-11" onClick={() => send(kind, scan)}>
              {label}
            </Button>
          ))}
          <p className="text-xs text-muted-foreground">Se for uma fatura, não leio pela foto: baixe o PDF ou o CSV no app do banco.</p>
        </div>
      )}
    </section>
  )
}
