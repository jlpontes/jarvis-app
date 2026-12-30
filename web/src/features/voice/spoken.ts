/** O texto como se fala. O que está na tela não muda: isto só vai para a voz. */

const MONTHS = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro']
const count = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`

function money(whole: string, cents = '00'): string {
  const reais = Number(whole.replaceAll('.', ''))
  const rest = Number(cents)
  const parts = [reais > 0 || rest === 0 ? count(reais, 'real', 'reais') : '', rest > 0 ? count(rest, 'centavo', 'centavos') : '']
  return parts.filter(Boolean).join(' e ')
}

function day(whole: string, d: string, m: string, y?: string): string {
  const month = MONTHS[Number(m) - 1]
  if (!month || Number(d) < 1 || Number(d) > 31) return whole
  return `${Number(d) === 1 ? 'primeiro' : Number(d)} de ${month}${y ? ` de ${y}` : ''}`
}

/** "R$ 32,50 às 14:30 de 07/01" → "32 reais e 50 centavos às 14 e 30 de 7 de janeiro". */
export function spokenText(text: string): string {
  return text
    .replaceAll(/[*_`]/g, '')
    .replaceAll(/^\s*[-•]\s*/gm, '')
    .replaceAll(/-\s?(?=R\$)/g, 'menos ')
    .replaceAll(/R\$\s?(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d{2}))?(?!\d)/g, (_, whole: string, cents?: string) => money(whole, cents))
    .replaceAll(/(?<!parcela )(?<![\d/])(\d{2})\/(\d{2})(?:\/(\d{4}))?(?![\d/])/gi, day)
    .replaceAll(/\b\d{1,3}(?:\.\d{3})+\b/g, (number) => number.replaceAll('.', '')) // "6.000" não é "seis ponto zero"
    .replaceAll(/\b(\d{1,2}):(\d{2})\b/g, (_, h: string, m: string) => (m === '00' ? count(Number(h), 'hora', 'horas') : `${Number(h)} e ${Number(m)}`))
    .replaceAll(/\b(\d{1,2})h(\d{2})?\b/g, (_, h: string, m?: string) => count(Number(h), 'hora', 'horas') + (m && m !== '00' ? ` e ${Number(m)}` : ''))
    .replaceAll(/\b(\d+) ?min\b/g, (_, n: string) => count(Number(n), 'minuto', 'minutos'))
    .replaceAll(/(\d) ?%/g, '$1 por cento')
    .replaceAll(/#(?=\d)/g, 'número ')
    .replaceAll('#', '')
    .replaceAll(/\s*·\s*/g, ', ')
    .replaceAll(/\s*\n+\s*/g, '. ')
    .replaceAll(/([.!?:;,])\. /g, '$1 ')
    .trim()
}

/**
 * As frases da resposta, sem perder nenhum caractere: juntas, dão o texto de volta.
 * Uma por vez, a fala para na hora e a tela mostra em que ponto ela está.
 */
export function sentences(text: string): string[] {
  const parts = text.match(/[^\n]*?(?:[.!?…]+(?=\s|$)\s*|\n+|$)/g) ?? []
  const found: string[] = []
  for (const part of parts) {
    if (!part) continue
    // Um pedaço sem palavra nenhuma ("..." ou uma linha vazia) fica com o anterior.
    if (found.length > 0 && !/[\p{L}\p{N}]/u.test(part)) found[found.length - 1] += part
    else found.push(part)
  }
  return found
}

const plain = (text: string) =>
  text
    .normalize('NFD')
    .replaceAll(/\p{M}/gu, '')
    .toLowerCase()
    .replaceAll(/[^a-z ]/g, ' ')
    .split(/\s+/)
    .filter(Boolean)
    .join(' ')

const GOODBYE = /^(?:(?:nao|ok|certo|beleza|jarvis|e|era|muito|por hoje|por enquanto|obrigad[oa]|valeu|tchau|so isso|mais nada|pode parar|para|pare|ate mais|ate logo)(?: |$))+$/
const ENOUGH = /obrigad|valeu|tchau|so isso|mais nada|parar?\b|pare\b|ate (?:mais|logo)/

/** "Só isso, obrigado", quando ele voltou a ouvir sozinho: encerra, e não é uma pergunta. */
export function isGoodbye(text: string): boolean {
  const said = plain(text)
  return GOODBYE.test(said) && ENOUGH.test(said)
}
