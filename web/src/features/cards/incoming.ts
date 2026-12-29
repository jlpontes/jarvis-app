import { isPhoto } from '@/lib/photo'

/** O arquivo escolhido numa tela, a caminho da que cuida dele. Vive só na memória da página. */
let waiting: File | null = null

export const SHEETS = '.csv,.xlsx,.ofx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'

export const ACCEPTED = `${SHEETS},.pdf,application/pdf`

export const isPdf = (file: File) => file.type === 'application/pdf' || file.name.toLowerCase().endsWith('.pdf')

/** Uma foto vira lançamento; uma planilha, fatura; um PDF, o que ele for. */
export const pageFor = (file: File) => (isPdf(file) ? '/arquivo' : isPhoto(file) ? '/financas' : '/faturas')

/** O nome, na pasta Jarvis-entrada, do arquivo que deu origem a este. */
const origins = new WeakMap<File, string>()
export const cameFrom = (file: File) => origins.get(file)
export const setOrigin = (file: File, name: string) => void origins.set(file, name)

/** Um arquivo novo feito a partir de outro (sem a senha, ou só a página) continua sendo o mesmo da pasta. */
export function derived(from: File, content: string, name: string, type: string): File {
  const file = new File([Uint8Array.from(atob(content), (c) => c.charCodeAt(0))], name, { type })
  const origin = origins.get(from)
  if (origin) origins.set(file, origin)
  return file
}

export function handOver(file: File): void {
  waiting = file
}

export function waitingFile(): File | null {
  return waiting
}

export function clearWaiting(): void {
  waiting = null
}
