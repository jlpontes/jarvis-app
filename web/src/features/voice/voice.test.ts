import { describe, expect, it } from 'vitest'
import { EndOfSpeech, encodeWav } from './audio'
import { localVoices, spokenText } from './speech'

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
  it('não para antes de a pessoa falar', () => expect(run([[0.002, 20_000]])).toBeNull())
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
    expect(spokenText('**Para hoje:**\n- 14:00 Dentista\n- Luz.\nFim')).toBe('Para hoje: 14:00 Dentista. Luz. Fim')
  })
})
