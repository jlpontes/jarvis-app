import { PAGES, type Command } from '@/features/palette/commands'

/** Nome e ícone vêm da paleta: uma tela se chama igual no menu e na busca. */
function page(to: string): Command {
  const found = PAGES.find((item) => item.to === to)
  if (!found) throw new Error(`Tela fora da paleta: ${to}`)
  return found
}

export const DAY = page('/hoje')
export const MONEY = page('/financas')

/** O que se usa de vez em quando, um toque mais longe. */
export const MORE = [
  { title: 'Dia', pages: ['/metas', '/evolucao', '/tarefas', '/agenda', '/rotina', '/treino', '/revisao'].map(page) },
  { title: 'Saber', pages: ['/aprendizado', '/memoria'].map(page) },
  { title: 'Sistema', pages: ['/atividade', '/copia', '/comecar'].map(page) },
]

const UNDER_DAY = ['/hoje', '/dia']
const UNDER_MONEY = ['/financas', '/gastos', '/mes', '/faturas', '/extrato', '/salario', '/investimentos', '/arquivo']

export type Section = 'day' | 'money' | 'talk' | 'more'

/** A parte do app em que a tela está, para o menu nunca ficar sem nada marcado. */
export function sectionOf(pathname: string): Section {
  if (UNDER_DAY.includes(pathname)) return 'day'
  if (UNDER_MONEY.includes(pathname)) return 'money'
  return pathname === '/conversa' ? 'talk' : 'more'
}
