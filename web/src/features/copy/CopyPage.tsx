import { useMutation } from '@tanstack/react-query'
import { Check, ShieldCheck } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { getCopy } from '@/api/client'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'

const MIN = 12 // o mesmo mínimo do servidor

/** No celular, o painel de compartilhar oferece Arquivos e a nuvem; no computador, é um download comum. */
function canShare(file: File): boolean {
  return window.matchMedia('(pointer: coarse)').matches && (navigator.canShare?.({ files: [file] }) ?? false)
}

async function keep(file: File): Promise<boolean> {
  if (canShare(file)) {
    try {
      await navigator.share({ files: [file] })
      return true
    } catch (error) {
      if (error instanceof DOMException && error.name === 'AbortError') return false // a pessoa fechou o painel
    }
  }
  const url = URL.createObjectURL(file)
  const link = document.createElement('a')
  link.href = url
  link.download = file.name
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 60_000)
  return true
}

/** Tudo o que está no Jarvis num arquivo só, que abre apenas com a senha. */
export function CopyPage() {
  const [password, setPassword] = useState('')
  const [again, setAgain] = useState('')
  const [kept, setKept] = useState(false)
  const copy = useMutation({ mutationFn: (value: string) => getCopy(value) })
  const problem = password.length < MIN ? null : again && again !== password ? 'As senhas não são iguais.' : null
  const ready = password.length >= MIN && again === password

  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (!ready) return
    setKept(false)
    copy.mutate(password)
  }
  const restart = () => {
    setPassword('')
    setAgain('')
    setKept(false)
    copy.reset()
  }

  return (
    <section className="flex flex-col gap-6">
      <header>
        <h1 className="text-xl font-semibold tracking-tight">Cópia de segurança</h1>
        <p className="mt-1 text-sm text-balance text-muted-foreground">
          Tudo o que está no Jarvis num arquivo só, protegido por senha. Guarde fora deste computador: na sua nuvem pessoal ou num pendrive.
        </p>
      </header>

      {copy.data ? (
        <div className="flex flex-col gap-4 rounded-[var(--radius)] border bg-card p-5">
          <output className="flex items-start gap-3 text-sm">
            {kept ? <Check className="size-5 shrink-0 text-primary" aria-hidden /> : <ShieldCheck className="size-5 shrink-0 text-primary" aria-hidden />}
            <span className="min-w-0 break-words">
              {kept ? 'Entregue. Confira se o arquivo está onde você queria: ' : 'A cópia está pronta: '}
              <span className="font-medium">{copy.data.name}</span>
            </span>
          </output>
          <Button className="h-11" onClick={() => void keep(copy.data).then((done) => done && setKept(true))}>
            {kept ? 'Salvar de novo' : 'Salvar o arquivo'}
          </Button>
          <Button variant="ghost" className="h-11" onClick={restart}>
            Fazer outra
          </Button>
        </div>
      ) : (
        <form onSubmit={submit} className="flex flex-col gap-5">
          <div className="flex flex-col gap-2">
            <Label htmlFor="copy-password">Senha da cópia</Label>
            <Input
              id="copy-password"
              type="password"
              autoComplete="new-password"
              value={password}
              maxLength={200}
              aria-describedby="copy-help"
              onChange={(e) => setPassword(e.target.value)}
              className="h-11"
            />
            <p id="copy-help" className="text-xs text-muted-foreground">
              Pelo menos {MIN} caracteres; uma frase funciona bem. O Jarvis não guarda esta senha, e sem ela ninguém abre a cópia, nem você.
              Anote num gerenciador de senhas.
            </p>
          </div>
          <div className="flex flex-col gap-2">
            <Label htmlFor="copy-again">Repita a senha</Label>
            <Input
              id="copy-again"
              type="password"
              autoComplete="new-password"
              value={again}
              maxLength={200}
              onChange={(e) => setAgain(e.target.value)}
              className="h-11"
            />
            {(problem ?? copy.error?.message) && (
              <p role="alert" className="text-sm">
                {problem ?? copy.error?.message}
              </p>
            )}
          </div>
          <Button type="submit" className="h-11" disabled={!ready || copy.isPending}>
            {copy.isPending ? 'Preparando…' : 'Preparar a cópia'}
          </Button>
        </form>
      )}
    </section>
  )
}
