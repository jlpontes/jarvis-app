"""Confere o áudio que chega do navegador: WAV, mono, 16 kHz, 16 bits. Só a biblioteca padrão."""

import io
import sys
import wave
from array import array

from jarvis.core.errors import JarvisError

RATE = 16_000
MAX_SECONDS = 60
MAX_BYTES = RATE * 2 * MAX_SECONDS + 4096
# Volume do trecho mais alto (0 a 32767). Abaixo disso é silêncio ou ruído de fundo.
MIN_LOUDNESS = 180


def read_wav(data: bytes) -> array[int]:
    """As amostras do áudio, ou JarvisError se o formato não for o combinado."""
    try:
        with wave.open(io.BytesIO(data)) as wav:
            shape = (wav.getnchannels(), wav.getsampwidth(), wav.getframerate())
            frames = wav.readframes(wav.getnframes())
    except (wave.Error, EOFError, ValueError) as exc:
        raise JarvisError("Não consegui ler o áudio. Tente gravar de novo.") from exc
    if shape != (1, 2, RATE):
        raise JarvisError("Áudio em formato inesperado: precisa ser mono, 16 bits, 16 kHz.")
    samples = array("h", frames[: len(frames) // 2 * 2])
    if sys.byteorder == "big":  # o WAV é sempre little-endian
        samples.byteswap()
    if len(samples) > RATE * MAX_SECONDS:
        raise JarvisError(f"Áudio longo demais: fale por até {MAX_SECONDS} segundos.")
    return samples


def loudness(samples: array[int]) -> float:
    """O volume (RMS) do décimo de segundo mais alto."""
    size = RATE // 10
    loudest = 0.0
    for start in range(0, len(samples), size):
        part = samples[start : start + size]
        loudest = max(loudest, sum(s * s for s in part) / len(part))
    return loudest**0.5
