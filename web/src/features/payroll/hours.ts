/** 10110 minutos → "168:30", como a pessoa digita. */
export function hoursToInput(minutes: number): string {
  const rest = minutes % 60
  return `${Math.floor(minutes / 60)}${rest ? `:${String(rest).padStart(2, '0')}` : ''}`
}

/** 510 → "8h30". */
export function formatHours(minutes: number): string {
  const rest = minutes % 60
  return `${Math.floor(minutes / 60)}h${rest ? String(rest).padStart(2, '0') : ''}`
}
