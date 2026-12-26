import { useSyncExternalStore } from 'react'

/** A fala do Jarvis usa as vozes do próprio aparelho: o texto não vai para a internet. */

const STORAGE = 'jarvis:voz'

export type VoiceSettings = { speak: boolean; voice: string | null; rate: number }
const DEFAULTS: VoiceSettings = { speak: true, voice: null, rate: 1.1 }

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

let speaking = false
const setSpeaking = (value: boolean) => {
  speaking = value
  notify()
}

export function useSpeaking(): boolean {
  return useSyncExternalStore(subscribe, () => speaking)
}

export function stopSpeaking(): void {
  if ('speechSynthesis' in window) speechSynthesis.cancel()
  setSpeaking(false)
}

/** O texto como se fala: sem marcas e com pausa entre as linhas. */
export function spokenText(text: string): string {
  return text
    .replaceAll(/[*_`#]/g, '')
    .replaceAll(/^\s*[-•]\s*/gm, '')
    .replaceAll(/\s*\n+\s*/g, '. ')
    .replaceAll(/([.!?:;,])\. /g, '$1 ')
    .trim()
}

export function speak(text: string, { force = false } = {}): void {
  const { speak: enabled, voice, rate } = currentSettings()
  if ((!enabled && !force) || !('speechSynthesis' in window)) return
  const available = localVoices(speechSynthesis.getVoices())
  const chosen = available.find((v) => v.name === voice) ?? available[0]
  if (!chosen) return // sem voz local, o Jarvis só escreve
  stopSpeaking()
  const utterance = new SpeechSynthesisUtterance(spokenText(text))
  utterance.voice = chosen
  utterance.lang = chosen.lang
  utterance.rate = rate
  utterance.addEventListener('end', () => setSpeaking(false))
  utterance.addEventListener('error', () => setSpeaking(false))
  setSpeaking(true)
  speechSynthesis.speak(utterance)
}
