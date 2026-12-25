/** Dinheiro em centavos inteiros, como no servidor. */

const BRL = new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' })

export function formatCents(cents: number): string {
  // O Intl usa um espaço que não quebra linha; o espaço comum facilita comparar e copiar.
  return BRL.format(cents / 100).replaceAll('\u00a0', ' ')
}

/** 3250 → "32,50", para preencher o campo de edição. */
export function centsToInput(cents: number): string {
  return `${Math.trunc(cents / 100)},${String(cents % 100).padStart(2, '0')}`
}
