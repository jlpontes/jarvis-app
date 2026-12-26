import { ChevronLeft, Upload } from 'lucide-react'
import { useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router'
import type { AccountImport } from '@/api/client'
import { ConfirmButton } from '@/components/ConfirmButton'
import { EmptyState, ErrorState, LoadingRows } from '@/components/StatusViews'
import { Button } from '@/components/ui/button'
import { ACCEPTED } from '@/features/cards/incoming'
import { PreviewSheet } from '@/features/cards/PreviewSheet'
import { formatCents } from '@/lib/money'
import { useAccounts, useRemoveAccount } from './useAccounts'

const fullDay = (iso: string) => `${iso.slice(8)}/${iso.slice(5, 7)}/${iso.slice(0, 4)}`

export function AccountsPage() {
  const [file, setFile] = useState<File | null>(null)
  const input = useRef<HTMLInputElement>(null)
  const navigate = useNavigate()
  const accounts = useAccounts()

  return (
    <section className="flex flex-col gap-6">
      <header className="flex items-center gap-1">
        <Button asChild variant="ghost" size="icon" className="-ml-3 size-11">
          <Link to="/financas" aria-label="Voltar para Finanças">
            <ChevronLeft className="size-5" aria-hidden />
          </Link>
        </Button>
        <h1 className="flex-1 text-xl font-semibold tracking-tight">Extratos</h1>
        <Button className="h-11 gap-1.5 px-4" onClick={() => input.current?.click()}>
          <Upload className="size-5" aria-hidden />
          Trazer extrato
        </Button>
        <input
          ref={input}
          type="file"
          accept={ACCEPTED}
          aria-label="Arquivo do extrato"
          className="hidden"
          onChange={(event) => {
            setFile(event.target.files?.[0] ?? null)
            event.target.value = '' // escolher o mesmo arquivo de novo também conta
          }}
        />
      </header>

      {accounts.isPending && <LoadingRows />}
      {accounts.isError && <ErrorState message={accounts.error.message} onRetry={() => void accounts.refetch()} />}
      {accounts.data?.length === 0 && (
        <EmptyState title="Nenhum extrato por aqui ainda.">
          No app do banco, exporte o extrato da conta em CSV, OFX ou Excel (.xlsx) e traga o arquivo. Salário, Pix e boletos entram em Finanças, sem
          repetir o que você já lançou. Ele fica só neste computador.
        </EmptyState>
      )}
      {accounts.data && accounts.data.length > 0 && (
        <>
          <ul aria-label="Extratos" className="divide-y rounded-[var(--radius)] border bg-card">
            {accounts.data.map((item) => (
              <Row key={item.id} item={item} />
            ))}
          </ul>
          <p className="text-xs text-muted-foreground">
            Pode trazer períodos que se cruzam: o que já veio não entra de novo. Os lançamentos estão em Finanças.
          </p>
        </>
      )}

      <PreviewSheet
        file={file}
        onClose={() => setFile(null)}
        onSaved={(statement) => {
          setFile(null)
          if (statement !== 'account') void navigate('/faturas')
        }}
      />
    </section>
  )
}

function Row({ item }: { item: AccountImport }) {
  const remove = useRemoveAccount()
  const period = `${fullDay(item.first_day)} a ${fullDay(item.last_day)}`
  return (
    <li className="flex items-center justify-between gap-3 px-4 py-3">
      <div className="min-w-0">
        <p className="text-sm font-medium break-words">{item.account}</p>
        <p className="text-xs text-muted-foreground tabular-nums">{period}</p>
        <p className="text-xs text-muted-foreground tabular-nums">
          {item.count === 0
            ? 'nenhum lançamento novo'
            : `entrou ${formatCents(item.income_cents)}, saiu ${formatCents(item.expense_cents)}`}
        </p>
      </div>
      <ConfirmButton label="Apagar" title={`Apagar o extrato ${item.account} de ${period}?`} onConfirm={() => remove.mutate(item.id)}>
        Os lançamentos que ele criou em Finanças também somem. O que você lançou à mão fica.
      </ConfirmButton>
    </li>
  )
}
