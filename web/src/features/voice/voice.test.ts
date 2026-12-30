import { describe, expect, it } from 'vitest'
import { EndOfSpeech, encodeWav } from './audio'
import { localVoices } from './speech'
import { isGoodbye, sentences, spokenText } from './spoken'

const run = (levels: [level: number, ms: number][]) => {
  const speech = new EndOfSpeech()
  let now = 0
  for (const [level, ms] of levels) {
    for (const until = now + ms; now < until; now += 50) if (speech.push(level, now)) return now
  }
  return null
}

const voice = (name: string, lang = 'pt-BR', localService = true) => ({ name, lang, localService })

describe('encodeWav', () => {
  it('escreve um WAV mono de 16 bits a 16 kHz', async () => {
    const view = new DataView(await encodeWav(new Float32Array([0, 1, -1, 2])).arrayBuffer())
    expect(view.byteLength).toBe(44 + 8)
    expect([view.getUint16(22, true), view.getUint32(24, true), view.getUint16(34, true)]).toEqual([1, 16000, 16])
    expect([44, 46, 48, 50].map((at) => view.getInt16(at, true))).toEqual([0, 32767, -32768, 32767])
  })
})

describe('EndOfSpeech', () => {
  it('espera a pessoa começar, mas não para sempre', () => {
    expect(run([[0.002, 7000]])).toBeNull()
    expect(run([[0.002, 20_000]])).toBe(8000)
  })
  it('para depois de um silêncio', () => expect(run([[0.002, 500], [0.2, 1000], [0.002, 5000]])).toBe(3100))
  it('uma pausa curta não corta a frase', () =>
    expect(run([[0.2, 1000], [0.002, 1000], [0.2, 1000], [0.002, 1000]])).toBeNull())
})

describe('localVoices', () => {
  it('só do aparelho e em pt-BR, as melhores primeiro', () => {
    const list = [
      voice('Google português do Brasil', 'pt-BR', false),
      voice('Joana', 'pt-PT'),
      voice('Eddy'),
      voice('Luciana', 'pt_BR'),
      voice('Luciana (Premium)'),
    ]
    expect(localVoices(list).map((v) => v.name)).toEqual(['Luciana (Premium)', 'Luciana', 'Eddy'])
  })
})

describe('spokenText', () => {
  it('vira frase corrida', () => {
    expect(spokenText('**Para hoje:**\n- 14:00 Dentista\n- Luz.\nFim')).toBe('Para hoje: 14 horas Dentista. Luz. Fim')
  })
  it.each([
    ['R$ 32,50', '32 reais e 50 centavos'],
    ['R$ 1.234,00', '1234 reais'],
    ['R$ 1,01', '1 real e 1 centavo'],
    ['R$ 0,50', '50 centavos'],
    ['Saldo: -R$ 10,00', 'Saldo: menos 10 reais'],
    ['14:30 às 16:00', '14 e 30 às 16 horas'],
    ['às 19h e 3h55 no total', 'às 19 horas e 3 horas e 55 no total'],
    ['até 07/01', 'até 7 de janeiro'],
    ['01/12/2027', 'primeiro de dezembro de 2027'],
    ['Loja, parcela 01/12', 'Loja, parcela 01/12'],
    ['40 min, 110% do CDI', '40 minutos, 110 por cento do CDI'],
    ['6.000 reais, ou 1.754,80', '6000 reais, ou 1754,80'],
    ['Tarefa #12', 'Tarefa número 12'],
  ])('%s', (written, said) => expect(spokenText(written)).toBe(said))
})

describe('sentences', () => {
  const text = 'Você gastou R$ 1.234,56. Quer ver?\n\n- 14:00 Dentista\n- Luz...\n'
  it('corta em frases sem perder nada', () => {
    expect(sentences(text)).toEqual(['Você gastou R$ 1.234,56. ', 'Quer ver?\n\n', '- 14:00 Dentista\n', '- Luz...\n'])
    expect(sentences(text).join('')).toBe(text)
  })
  it('texto vazio não tem o que falar', () => expect(sentences('')).toEqual([]))
})

describe('isGoodbye', () => {
  it.each(['Só isso, obrigado.', 'Tchau!', 'Não, valeu', 'pode parar'])('%s encerra', (said) => expect(isGoodbye(said)).toBe(true))
  it.each(['Obrigado, e quanto gastei hoje?', 'Para amanhã', 'Não', 'para de me lembrar da água'])('%s não', (said) => expect(isGoodbye(said)).toBe(false))
})
