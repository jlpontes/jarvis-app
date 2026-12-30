import {
  Banknote,
  BookOpen,
  Brain,
  CalendarDays,
  CalendarPlus,
  CalendarRange,
  ChartLine,
  ChartNoAxesColumn,
  CheckSquare,
  CirclePlus,
  CreditCard,
  Dumbbell,
  History,
  Landmark,
  Lightbulb,
  ListChecks,
  MessageCircle,
  NotebookPen,
  Receipt,
  Repeat,
  SearchCheck,
  ShieldCheck,
  SlidersHorizontal,
  Sun,
  Target,
  Timer,
  TrendingUp,
  Wallet,
  type LucideIcon,
} from 'lucide-react'
import type { Hit, HitKind } from '@/api/client'
import { plain } from '@/lib/text'

export type Command = { label: string; to: string; icon: LucideIcon; words: string }

/** O que se faz mais vezes, primeiro. `words`: outros jeitos de procurar o mesmo. */
export const ACTIONS: Command[] = [
  { label: 'Nova tarefa', to: '/tarefas?novo=1', icon: CirclePlus, words: 'criar adicionar lembrete' },
  { label: 'Lançar gasto ou receita', to: '/financas?novo=1', icon: Receipt, words: 'novo dinheiro despesa paguei recebi' },
  { label: 'Nova meta', to: '/metas?novo=1', icon: Target, words: 'criar projeto objetivo juntar' },
  { label: 'Marcar compromisso', to: '/agenda?novo=1', icon: CalendarPlus, words: 'novo evento agenda aula' },
  { label: 'Começar um foco', to: '/dia?foco=1', icon: Timer, words: 'estudar cronometro pomodoro concentrar tempo' },
  { label: 'Anotar aprendizado', to: '/aprendizado?novo=1', icon: Lightbulb, words: 'nova nota aprendi diario' },
]

export const PAGES: Command[] = [
  { label: 'Meu dia', to: '/hoje', icon: Sun, words: 'inicio hoje' },
  { label: 'O dia todo', to: '/dia', icon: CalendarRange, words: 'hoje habitos plano completo' },
  { label: 'Conversa', to: '/conversa', icon: MessageCircle, words: 'chat jarvis perguntar' },
  { label: 'Rotina', to: '/rotina', icon: Repeat, words: 'habitos semana norte' },
  { label: 'Metas', to: '/metas', icon: Target, words: 'objetivos projetos passos juntar viagem peso' },
  { label: 'Evolução', to: '/evolucao', icon: ChartLine, words: 'graficos historico tempo progresso patrimonio meses' },
  { label: 'Tarefas', to: '/tarefas', icon: CheckSquare, words: 'pendentes lista' },
  { label: 'Dinheiro', to: '/financas', icon: Wallet, words: 'financas gastos contas orcamento liberdade' },
  { label: 'Procurar gastos', to: '/gastos', icon: SearchCheck, words: 'quanto total somar lugar categoria' },
  { label: 'Faturas', to: '/faturas', icon: CreditCard, words: 'cartao parcelas importar csv excel nubank' },
  { label: 'Extratos', to: '/extrato', icon: Landmark, words: 'conta corrente banco pix ofx csv importar' },
  { label: 'Investimentos', to: '/investimentos', icon: TrendingUp, words: 'cdi cdb previdencia rendimento aporte reserva' },
  { label: 'Salário', to: '/salario', icon: Banknote, words: 'bruto liquido holerite hora extra inss imposto horas' },
  { label: 'Agenda', to: '/agenda', icon: CalendarDays, words: 'calendario compromissos aulas' },
  { label: 'Aprendizado', to: '/aprendizado', icon: BookOpen, words: 'diario notas estudo passo' },
  { label: 'Memória', to: '/memoria', icon: Brain, words: 'lembrar guardar sobre mim fatos' },
  { label: 'Revisão da semana', to: '/revisao', icon: ListChecks, words: 'domingo tema' },
  { label: 'Fechamento do mês', to: '/mes', icon: ChartNoAxesColumn, words: 'resumo mensal balanco como foi' },
  { label: 'Treino', to: '/treino', icon: Dumbbell, words: 'academia gymapp ficha' },
  { label: 'Primeiros passos', to: '/comecar', icon: ListChecks, words: 'comecar configurar cadastrar salario contas aulas' },
  { label: 'Atividade', to: '/atividade', icon: History, words: 'historico registro log o que mudou sair de todos aparelhos sessao' },
  { label: 'Cópia de segurança', to: '/copia', icon: ShieldCheck, words: 'backup guardar baixar senha cifrada restaurar' },
  { label: 'Ajustes da rotina', to: '/rotina/ajustes', icon: SlidersHorizontal, words: 'configurar modos habitos semestre norte' },
]

/**
 * Cada palavra digitada precisa começar uma palavra do comando. Quem casa no nome vem antes; os
 * sinônimos só entram com 3 letras, para não passar na frente do que a pessoa procura.
 */
export function matchCommands(commands: Command[], text: string): Command[] {
  const typed = plain(text).split(/\s+/).filter(Boolean)
  if (typed.length === 0) return commands
  const startsAll = (where: string) => {
    const words = plain(where).split(/\s+/)
    return typed.every((t) => words.some((word) => word.startsWith(t)))
  }
  const byLabel = commands.filter((c) => startsAll(c.label))
  if (typed.join('').length < 3) return byLabel
  const byWords = commands.filter((c) => !byLabel.includes(c) && startsAll(`${c.label} ${c.words}`))
  return [...byLabel, ...byWords]
}

export const HIT_KIND: Record<HitKind, { label: string; icon: LucideIcon }> = {
  task: { label: 'Tarefa', icon: CheckSquare },
  goal: { label: 'Meta', icon: Target },
  event: { label: 'Agenda', icon: CalendarDays },
  money: { label: 'Dinheiro', icon: Wallet },
  note: { label: 'Aprendizado', icon: BookOpen },
  fact: { label: 'Memória', icon: Brain },
  day: { label: 'Diário', icon: NotebookPen },
  week: { label: 'Revisão da semana', icon: ListChecks },
}

const same = (a: Hit, b: Hit) => a.kind === b.kind && a.id === b.id && a.date === b.date

/** O que já apareceu pelas palavras não se repete embaixo. */
export const notAmong = (found: Hit[], shown: Hit[]): Hit[] => found.filter((hit) => !shown.some((other) => same(hit, other)))

function query(values: Record<string, string | number | null | undefined>): string {
  const params = new URLSearchParams()
  for (const [name, value] of Object.entries(values)) if (value != null) params.set(name, String(value))
  return params.toString()
}

/** O endereço que abre o achado no lugar dele. */
export function hitLink(hit: Hit): string {
  switch (hit.kind) {
    case 'task':
      return `/tarefas?${query({ abrir: hit.id })}`
    case 'goal':
      return `/metas?${query({ abrir: hit.id })}`
    case 'event':
      return `/agenda?${query({ dia: hit.date, abrir: hit.id })}`
    case 'money':
      return `/financas?${query({ mes: hit.date?.slice(0, 7), abrir: hit.id })}`
    case 'note':
      return `/aprendizado?${query({ texto: hit.title, abrir: hit.id })}`
    case 'fact':
      return `/memoria?${query({ texto: hit.title })}`
    case 'day':
    case 'week':
      return `/revisao?${query({ semana: hit.date })}`
  }
}
