/** Minúsculas e sem acento, como `plain` no servidor. */
export function plain(text: string): string {
  return text.toLowerCase().normalize('NFD').replace(/\p{M}/gu, '')
}

const list = new Intl.ListFormat('pt-BR')

/** "Luz, Água e Internet". */
export function listed(names: string[]): string {
  return list.format(names)
}
