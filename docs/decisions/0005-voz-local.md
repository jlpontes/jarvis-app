# 0005: voz no próprio computador

**Data:** 2026-12-25 · **Situação:** aceita

## Contexto

Falar é mais rápido que digitar, mas a voz diz muito sobre a pessoa. A decisão 0004 já manteve a IA
no computador; a voz precisa seguir a mesma regra.

## Decisão

- **Fala → texto:** Whisper `large-v3-turbo` (versão compacta, 574 MB) pela biblioteca
  `pywhispercpp`, dentro do servidor. Num Mac com chip M5 Max, uma frase leva cerca de 0,2 s.
- **Áudio:** o navegador grava e entrega WAV mono de 16 kHz. Assim o servidor não precisa do ffmpeg.
- **Texto → fala:** as vozes do próprio aparelho (`speechSynthesis`), só as marcadas como locais.
- **Voz não aprova:** um "sim" falado nunca confirma um cartão. A regra fica no servidor.

## Alternativas

- `edge-tts`: vozes ótimas, mas o texto vai para a Microsoft.
- Reconhecimento do Chrome: não precisa de modelo, mas o áudio vai para o Google.
- `mlx-whisper`: também é local, mas traz o PyTorch junto, com vários gigabytes a mais.

## Consequências

- O modelo carrega na primeira fala (alguns segundos) e sai da memória depois de 15 minutos parado.
- Fora do Mac (Docker, CI) a biblioteca não é instalada: o microfone não aparece e o resto funciona.
