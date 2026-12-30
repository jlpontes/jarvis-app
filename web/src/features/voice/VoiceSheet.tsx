import { Volume2 } from 'lucide-react'
import { useState } from 'react'
import { FormSheet } from '@/components/FormSheet'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { Label } from '@/components/ui/label'
import { Select } from '@/components/ui/select'
import { speak, useLocalVoices, useVoiceSettings } from './speech'

const RATES = [
  { value: 0.95, label: 'Calma' },
  { value: 1.1, label: 'Normal' },
  { value: 1.3, label: 'Rápida' },
]

/** Como o Jarvis fala. Fica guardado neste navegador. */
export function VoiceSheet() {
  const [open, setOpen] = useState(false)
  const [settings, change] = useVoiceSettings()
  const voices = useLocalVoices()

  return (
    <>
      <Button variant="ghost" size="icon" className="size-11 text-muted-foreground" aria-label="Voz do Jarvis" onClick={() => setOpen(true)}>
        <Volume2 className="size-[18px]" aria-hidden />
      </Button>
      <FormSheet
        open={open}
        onClose={() => setOpen(false)}
        title="Voz do Jarvis"
        description="Ele responde falando quando você pergunta falando. Tudo acontece neste computador."
      >
        <div className="flex flex-col gap-5">
          <Label className="flex min-h-11 items-center gap-3 font-normal">
            <Checkbox checked={settings.speak} onCheckedChange={(value) => change({ speak: value === true })} className="size-5" />
            Responder em voz alta
          </Label>
          <Label className="-mt-3 flex min-h-11 items-start gap-3 leading-snug font-normal">
            <Checkbox
              checked={settings.speak && settings.keepListening}
              disabled={!settings.speak}
              onCheckedChange={(value) => change({ keepListening: value === true })}
              className="size-5"
            />
            <span>
              Continuar ouvindo depois de responder
              <span className="mt-1 block text-xs text-muted-foreground">Para conversar sem tocar na tela. Ele para se você ficar 8 segundos sem falar, ou com “só isso”.</span>
            </span>
          </Label>
          {voices.length > 0 ? (
            <div className="grid grid-cols-2 gap-3">
              <div className="flex min-w-0 flex-col gap-2">
                <Label htmlFor="voice-name">Voz</Label>
                <Select id="voice-name" value={settings.voice ?? voices[0].name} onChange={(e) => change({ voice: e.target.value })}>
                  {voices.map((v) => (
                    <option key={v.voiceURI} value={v.name}>
                      {v.name.replace(/\s*\(.*portugu.*$/i, '')}
                    </option>
                  ))}
                </Select>
              </div>
              <div className="flex min-w-0 flex-col gap-2">
                <Label htmlFor="voice-rate">Velocidade</Label>
                <Select id="voice-rate" value={settings.rate} onChange={(e) => change({ rate: Number(e.target.value) })}>
                  {RATES.map((r) => (
                    <option key={r.value} value={r.value}>
                      {r.label}
                    </option>
                  ))}
                </Select>
              </div>
            </div>
          ) : (
            <p className="text-sm text-muted-foreground">Este aparelho não tem uma voz em português que funcione sem internet.</p>
          )}
          <Button variant="outline" className="h-11" disabled={voices.length === 0} onClick={() => speak('Às ordens. Como posso ajudar?', { force: true })}>
            Ouvir
          </Button>
          <p className="text-xs text-muted-foreground">
            Quer uma voz mais natural? No Mac: Ajustes do Sistema → Acessibilidade → Conteúdo Falado → Voz do Sistema →
            Gerenciar Vozes, e baixe uma voz em português marcada como “Premium” ou “Aprimorada”.
          </p>
        </div>
      </FormSheet>
    </>
  )
}
