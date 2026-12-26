/** Minúsculas e sem acento, como `plain` no servidor. */
export function plain(text: string): string {
  return text.toLowerCase().normalize('NFD').replace(/\p{M}/gu, '')
}
