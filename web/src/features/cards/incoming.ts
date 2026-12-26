/** O arquivo escolhido na Conversa, a caminho da tela de Faturas. Vive só na memória da página. */
let waiting: File | null = null

export const ACCEPTED = '.csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'

export function handOver(file: File): void {
  waiting = file
}

export function waitingFile(): File | null {
  return waiting
}

export function clearWaiting(): void {
  waiting = null
}
