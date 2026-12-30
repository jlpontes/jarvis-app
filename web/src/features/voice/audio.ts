/** O formato que o servidor espera: mono, 16 kHz, 16 bits. */
export const RATE = 16_000

export function encodeWav(samples: Float32Array, rate: number = RATE): Blob {
  const view = new DataView(new ArrayBuffer(44 + samples.length * 2))
  const text = (at: number, value: string) => [...value].forEach((c, i) => view.setUint8(at + i, c.charCodeAt(0)))
  text(0, 'RIFF')
  view.setUint32(4, 36 + samples.length * 2, true)
  text(8, 'WAVEfmt ')
  view.setUint32(16, 16, true)
  view.setUint16(20, 1, true) // PCM
  view.setUint16(22, 1, true) // mono
  view.setUint32(24, rate, true)
  view.setUint32(28, rate * 2, true)
  view.setUint16(32, 2, true)
  view.setUint16(34, 16, true)
  text(36, 'data')
  view.setUint32(40, samples.length * 2, true)
  samples.forEach((sample, i) => {
    const s = Math.max(-1, Math.min(1, sample))
    view.setInt16(44 + i * 2, s < 0 ? s * 0x8000 : s * 0x7fff, true)
  })
  return new Blob([view.buffer], { type: 'audio/wav' })
}

/** Uma pausa para pensar é mais curta que isto. */
const QUIET_MS = 1600
/** Aberto e ninguém falou: fecha, para o microfone não ficar ligado à toa. */
const PATIENCE_MS = 8000

/** Decide quando a pessoa terminou: falou alguma coisa e depois ficou quieta. */
export class EndOfSpeech {
  private noise = 0.01
  private spokenAt: number | null = null
  private quietSince: number | null = null
  private openedAt: number | null = null

  get heard(): boolean {
    return this.spokenAt !== null
  }

  /** `level`: volume de 0 a 1. Devolve `true` quando é hora de parar. */
  push(level: number, now: number): boolean {
    this.openedAt ??= now
    const loud = level > Math.max(0.018, this.noise * 3)
    if (loud) {
      this.spokenAt ??= now
      this.quietSince = null
      return false
    }
    this.noise = this.noise * 0.95 + level * 0.05
    this.quietSince ??= now
    if (this.spokenAt === null) return now - this.openedAt >= PATIENCE_MS
    return now - this.quietSince >= QUIET_MS
  }
}

const MAX_MS = 58_000

export type Recording = {
  /** Termina e devolve o áudio pronto para o servidor. */
  finish: () => Promise<Blob>
  cancel: () => void
}

type Options = { onLevel: (level: number) => void; onEnd: (heard: boolean) => void }

/** Abre o microfone. `onEnd` avisa que a pessoa parou de falar, ou que o tempo acabou. `heard`: ela chegou a falar. */
export async function startRecording({ onLevel, onEnd }: Options): Promise<Recording> {
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
  })
  const context = new AudioContext()
  const analyser = context.createAnalyser()
  analyser.fftSize = 1024
  context.createMediaStreamSource(stream).connect(analyser)

  const chunks: Blob[] = []
  const recorder = new MediaRecorder(stream)
  recorder.addEventListener('dataavailable', (event) => chunks.push(event.data))
  recorder.start()

  const frame = new Float32Array(analyser.fftSize)
  const speech = new EndOfSpeech()
  const started = performance.now()
  let ended = false
  const timer = window.setInterval(() => {
    analyser.getFloatTimeDomainData(frame)
    const level = Math.sqrt(frame.reduce((sum, s) => sum + s * s, 0) / frame.length)
    onLevel(level)
    const now = performance.now()
    if (!ended && (speech.push(level, now) || now - started > MAX_MS)) {
      ended = true
      onEnd(speech.heard)
    }
  }, 50)

  const release = () => {
    window.clearInterval(timer)
    for (const track of stream.getTracks()) track.stop() // apaga a luz do microfone
  }

  return {
    finish: async () => {
      const stopped = new Promise((resolve) => recorder.addEventListener('stop', resolve, { once: true }))
      recorder.stop()
      await stopped
      release()
      try {
        const audio = await context.decodeAudioData(await new Blob(chunks, { type: recorder.mimeType }).arrayBuffer())
        return encodeWav(await resample(audio))
      } finally {
        void context.close()
      }
    },
    cancel: () => {
      if (recorder.state !== 'inactive') recorder.stop()
      release()
      void context.close()
    },
  }
}

async function resample(audio: AudioBuffer): Promise<Float32Array> {
  const offline = new OfflineAudioContext(1, Math.max(1, Math.ceil(audio.duration * RATE)), RATE)
  const source = offline.createBufferSource()
  source.buffer = audio
  source.connect(offline.destination)
  source.start()
  return (await offline.startRendering()).getChannelData(0)
}
