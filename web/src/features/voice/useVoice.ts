import { useCallback, useEffect, useRef, useState } from 'react'
import { prepareVoice, transcribe } from '@/api/client'
import { useToast } from '@/components/Toast'
import { startRecording, type Recording } from './audio'
import { stopSpeaking } from './speech'

export type VoiceState = 'idle' | 'opening' | 'listening' | 'transcribing'

function explain(error: unknown): string {
  const name = error instanceof DOMException ? error.name : ''
  if (name === 'NotAllowedError') return 'O microfone está bloqueado. Libere o acesso no navegador e nos Ajustes do Mac.'
  if (name === 'NotFoundError') return 'Não encontrei nenhum microfone.'
  if (error instanceof DOMException) return 'Não consegui usar o microfone deste aparelho.' // a mensagem do navegador vem em inglês
  return error instanceof Error && error.message ? error.message : 'Não consegui gravar. Tente de novo.'
}

/** Apertar, falar e pronto: a gravação para sozinha quando a pessoa fica quieta. */
export function useVoice(onText: (text: string) => void) {
  const [state, setState] = useState<VoiceState>('idle')
  const [level, setLevel] = useState(0)
  const recording = useRef<Recording | null>(null)
  /** Muda a cada gravação: o que sobrou de uma cancelada não interfere na próxima. */
  const session = useRef(0)
  const toast = useToast()

  const cancel = useCallback(() => {
    session.current += 1
    recording.current?.cancel()
    recording.current = null
    setState('idle')
  }, [])
  useEffect(() => cancel, [cancel]) // sair da tela fecha o microfone

  const finish = useCallback(async () => {
    const current = recording.current
    if (!current) return
    recording.current = null
    const id = session.current
    setState('transcribing')
    try {
      const text = await transcribe(await current.finish())
      if (id !== session.current) return
      setState('idle')
      if (text) onText(text)
      else toast({ message: 'Não ouvi nada. Tente de novo, mais perto do microfone.' })
    } catch (error) {
      if (id !== session.current) return
      setState('idle')
      toast({ message: explain(error), tone: 'error' })
    }
  }, [onText, toast])

  const start = useCallback(async () => {
    stopSpeaking() // o Jarvis não fala por cima da pessoa, nem se ouve
    session.current += 1
    const id = session.current
    setState('opening')
    setLevel(0)
    prepareVoice().catch(() => {}) // só adianta o carregamento; o erro aparece na transcrição
    try {
      const opened = await startRecording({
        onLevel: setLevel,
        onEnd: () => id === session.current && void finish(),
      })
      if (id !== session.current) {
        opened.cancel()
        return
      }
      recording.current = opened
      setState('listening')
    } catch (error) {
      if (id !== session.current) return
      setState('idle')
      toast({ message: explain(error), tone: 'error', durationMs: 8000 })
    }
  }, [finish, toast])

  const toggle = useCallback(() => {
    if (state === 'listening') void finish()
    else if (state === 'idle') void start()
    else if (state === 'opening') cancel()
  }, [state, finish, start, cancel])

  return { state, level, toggle, cancel }
}
