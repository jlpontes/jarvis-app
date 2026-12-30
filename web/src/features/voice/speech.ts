import { useSyncExternalStore } from 'react'
import { sentences, spokenText } from './spoken'

/** A fala do Jarvis usa as vozes do próprio aparelho: o texto não vai para a internet. */

const STORAGE = 'jarvis:voz'

export type VoiceSettings = { speak: boolean; voice: string | null; rate: number; keepListening: boolean }
const DEFAULTS: VoiceSettings = { keepListening: false, speak: true, voice: null, rate: 1.1 }

const listeners = new Set<() => void>()
const notify = () => listeners.forEach((listener) => listener())
const subscribe = (listener: () => void) => {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

function load(): VoiceSettings {
  try {
    return { ...DEFAULTS, ...(JSON.parse(localStorage.getItem(STORAGE) ?? '{}') as Partial<VoiceSettings>) }
  } catch {
    return DEFAULTS
  }
}

let settings: VoiceSettings | null = null
const currentSettings = () => (settings ??= load())

export function useVoiceSettings(): [VoiceSettings, (change: Partial<VoiceSettings>) => void] {
  const value = useSyncExternalStore(subscribe, currentSettings)
  return [
    value,
    (change) => {
      settings = { ...currentSettings(), ...change }
      localStorage.setItem(STORAGE, JSON.stringify(settings))
      notify()
    },
  ]
}

type VoiceLike = Pick<SpeechSynthesisVoice, 'name' | 'lang' | 'localService'>

const BEST_FIRST = [/premium/i, /enhanced|aprimorad|melhorad|siri/i, /luciana/i, /./]
const score = (name: string) => BEST_FIRST.findIndex((pattern) => pattern.test(name))

/** Só vozes em português do Brasil que falam sem internet; as melhores primeiro. */
export function localVoices<T extends VoiceLike>(voices: readonly T[]): T[] {
  return voices
    .filter((v) => v.localService && v.lang.replace('_', '-').toLowerCase() === 'pt-br')
    .toSorted((a, b) => score(a.name) - score(b.name) || a.name.localeCompare(b.name))
}

let voices: SpeechSynthesisVoice[] = []

/** Fora do componente: uma função nova a cada desenho assinaria de novo, sem parar. */
function subscribeVoices(listener: () => void): () => void {
  if (!('speechSynthesis' in window)) return () => {}
  const update = () => {
    voices = localVoices(speechSynthesis.getVoices())
    listener()
  }
  update() // a lista costuma chegar um pouco depois de a página abrir
  speechSynthesis.addEventListener('voiceschanged', update)
  return () => speechSynthesis.removeEventListener('voiceschanged', update)
}

export function useLocalVoices(): SpeechSynthesisVoice[] {
  return useSyncExternalStore(subscribeVoices, () => voices)
}

/** O que está sendo falado. `turn`: a resposta da conversa, para a tela destacar a frase. */
export type Speaking = { turn: number | null; sentence: number; words: number }

let now: Speaking | null = null
/** Muda a cada fala: um aviso atrasado de uma fala interrompida não mexe na seguinte. */
let session = 0
const setNow = (value: Speaking | null) => {
  now = value
  notify()
}

export function useSpeaking(): Speaking | null {
  return useSyncExternalStore(subscribe, () => now)
}

/** Em que frase da resposta ele está, ou null. Só redesenha quem está sendo falado. */
export function useSpokenSentence(turn: number): number | null {
  return useSyncExternalStore(subscribe, () => (now?.turn === turn ? now.sentence : null))
}

const finished = new Set<() => void>()
/** Avisa quando uma resposta foi falada até o fim, e não quando foi interrompida. */
export function onSpoken(listener: () => void): () => void {
  finished.add(listener)
  return () => finished.delete(listener)
}

export function stopSpeaking(): void {
  session += 1
  if ('speechSynthesis' in window) speechSynthesis.cancel()
  if (now) setNow(null)
}

let unlocked = false
/** O iPhone só deixa falar depois de um toque: aproveita o toque no microfone para liberar a resposta. */
export function unlockSpeech(): void {
  if (unlocked || !('speechSynthesis' in window)) return
  unlocked = true
  const silent = new SpeechSynthesisUtterance(' ')
  silent.volume = 0
  speechSynthesis.speak(silent)
}

type SpeakOptions = { force?: boolean; turn?: number | null }

/** Fala frase por frase. Devolve false se este aparelho não vai falar. */
export function speak(text: string, { force = false, turn = null }: SpeakOptions = {}): boolean {
  const { speak: enabled, voice, rate } = currentSettings()
  if ((!enabled && !force) || !('speechSynthesis' in window)) return false
  const available = localVoices(speechSynthesis.getVoices())
  const chosen = available.find((v) => v.name === voice) ?? available[0]
  const parts = sentences(text)
  if (!chosen || parts.length === 0) return false // sem voz local, o Jarvis só escreve
  stopSpeaking()
  const id = session
  const next = (sentence: number) => {
    if (id !== session) return
    if (sentence >= parts.length) {
      setNow(null)
      if (turn !== null) finished.forEach((listener) => listener())
      return
    }
    setNow({ turn, sentence, words: 0 })
    const utterance = new SpeechSynthesisUtterance(spokenText(parts[sentence]))
    utterance.voice = chosen
    utterance.lang = chosen.lang
    utterance.rate = rate
    utterance.addEventListener('boundary', () => {
      if (id === session && now) setNow({ ...now, words: now.words + 1 })
    })
    utterance.addEventListener('end', () => next(sentence + 1))
    utterance.addEventListener('error', () => id === session && stopSpeaking())
    speechSynthesis.speak(utterance)
  }
  next(0)
  return true
}
