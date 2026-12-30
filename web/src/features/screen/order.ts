import type { Block } from '@/api/client'

/** O que dá para pôr em Meu dia, na ordem em que aparece para escolher. */
export const BLOCKS: { block: Block; title: string; hint: string }[] = [
  { block: 'habits', title: 'Hábitos de hoje', hint: 'A lista toda, para marcar sem sair daqui' },
  { block: 'agenda', title: 'Próximos dias', hint: 'Compromissos, aulas e provas da semana' },
  { block: 'north', title: 'Norte', hint: 'A sua meta e as horas já investidas nela' },
  { block: 'goals', title: 'Metas', hint: 'Quanto cada uma já andou' },
  { block: 'recall', title: 'Relembrar', hint: 'Algo que você aprendeu e vale rever' },
  { block: 'categories', title: 'Onde o dinheiro foi', hint: 'As maiores categorias do mês' },
  { block: 'months', title: 'Seis meses', hint: 'O que entrou e o que saiu, mês a mês' },
  { block: 'investments', title: 'Investimentos', hint: 'Quanto você tem hoje' },
  { block: 'freedom', title: 'Liberdade', hint: 'Quantos meses de vida já estão guardados' },
]

/** Troca o bloco de lugar com o vizinho. Na ponta, fica como está. */
export function moved(blocks: readonly Block[], block: Block, step: -1 | 1): Block[] {
  const from = blocks.indexOf(block)
  const to = from + step
  if (from < 0 || to < 0 || to >= blocks.length) return [...blocks]
  return blocks.map((item, i) => (i === from ? blocks[to] : i === to ? block : item))
}
