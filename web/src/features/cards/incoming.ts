/** O arquivo escolhido na Conversa, a caminho de Faturas ou, se é uma foto, de Finanças. Vive só na
 * memória da página. */
let waiting: File | null = null

export const ACCEPTED = '.csv,.xlsx,.ofx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'

export function handOver(file: File): void {
  waiting = file
}

export function waitingFile(): File | null {
  return waiting
}

export function clearWaiting(): void {
  waiting = null
}
