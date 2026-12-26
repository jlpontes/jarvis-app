"""Voz: o áudio é conferido antes, o silêncio não vira frase e a voz sozinha não aprova nada."""

import io
import math
import wave
from array import array
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from jarvis.api.app import create_app
from jarvis.assistant.models import ProposalStatus
from jarvis.assistant.service import SPOKEN_YES
from jarvis.assistant.store import ConversationStore
from jarvis.core.config import Settings
from jarvis.core.database import Database
from jarvis.core.errors import JarvisError
from jarvis.core.module import Context
from jarvis.core.registry import ModuleRegistry
from jarvis.voice.audio import MAX_BYTES, MIN_LOUDNESS, RATE, loudness, read_wav
from jarvis.voice.transcriber import WhisperTranscriber, clean
from tests.conftest import FIXED_NOW, TEST_TOKEN, Dispatch
from tests.unit.test_assistant import FakeModel, assistant, say, use


def tone(seconds: float = 1, volume: int = 8000) -> array[int]:
    count = int(RATE * seconds)
    return array("h", [int(volume * math.sin(i / 8)) for i in range(count)])


def wav(samples: array[int], rate: int = RATE, channels: int = 1) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as file:
        file.setnchannels(channels)
        file.setsampwidth(2)
        file.setframerate(rate)
        file.writeframes(samples.tobytes())
    return out.getvalue()


class FakeTranscriber:
    available = True

    def __init__(self, text: str = "oi") -> None:
        self.text, self.hint, self.prepared = text, "", 0

    def prepare(self) -> None:
        self.prepared += 1

    def transcribe(self, wav: bytes, hint: str = "") -> str:
        read_wav(wav)
        self.hint = hint
        return self.text


# --- Áudio ---


def test_reads_the_agreed_format() -> None:
    samples = tone(0.5)
    assert read_wav(wav(samples)) == samples


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (b"", "ler o áudio"),
        (b"RIFF....WAVE", "ler o áudio"),
        (wav(tone(), rate=44100), "formato"),
        (wav(tone(), channels=2), "formato"),
        (wav(array("h", bytes(2 * RATE * 61))), "longo demais"),
    ],
)
def test_refuses_other_formats(data: bytes, message: str) -> None:
    with pytest.raises(JarvisError, match=message):
        read_wav(data)


def test_loudness_finds_a_short_word_in_silence() -> None:
    silence = array("h", bytes(2 * RATE * 3))
    assert loudness(silence) < MIN_LOUDNESS
    assert loudness(silence + tone(0.2, 1500) + silence) > MIN_LOUDNESS


@pytest.mark.parametrize(
    ("heard", "text"),
    [
        (" Gastei 30  reais. ", "Gastei 30 reais."),
        ("[Música]", ""),
        ("Terima kasih.", ""),
        ("Legendas pela comunidade Amara.org", ""),
        ("(risos) Me lembra de ligar pro banco", "Me lembra de ligar pro banco"),
        ("Coloca música", "Coloca música"),
    ],
)
def test_clean(heard: str, text: str) -> None:
    assert clean(heard) == text


def test_without_the_model_voice_is_off(tmp_path: Path) -> None:
    whisper = WhisperTranscriber(tmp_path / "nada.bin")
    assert not whisper.available
    whisper.prepare()  # não faz nada, sem erro
    with pytest.raises(JarvisError, match="não está instalada"):
        whisper.transcribe(wav(tone()))


# --- API ---

HEADERS = {"authorization": f"Bearer {TEST_TOKEN}"}


def test_transcribe_route(settings: Settings, dispatch: Dispatch) -> None:
    fake = FakeTranscriber("Estudei 40 minutos.")
    with TestClient(create_app(settings, model=FakeModel(), transcriber=fake)) as client:
        client.post(
            "/api/rotina/salvar_habito", json={"name": "Leitura de HQ"}, headers=HEADERS
        ).raise_for_status()
        done = client.post("/api/voice/transcribe", content=wav(tone()), headers=HEADERS)
        assert done.json()["data"] == {"text": "Estudei 40 minutos."}
        assert "Leitura de HQ" in fake.hint
        assert client.get("/api/assistant", headers=HEADERS).json()["data"]["voice"] is True

        assert client.post("/api/voice/prepare", headers=HEADERS).status_code == 200
        assert fake.prepared == 1

        bad = client.post("/api/voice/transcribe", content=b"oi", headers=HEADERS)
        assert (bad.status_code, bad.json()["ok"]) == (400, False)
        huge = client.post("/api/voice/transcribe", content=bytes(MAX_BYTES + 1), headers=HEADERS)
        assert huge.status_code == 400 and "longo demais" in huge.json()["message"]
        assert client.post("/api/voice/transcribe", content=wav(tone())).status_code == 401


def test_voice_is_off_by_default(settings: Settings) -> None:
    with TestClient(create_app(settings, model=FakeModel())) as client:
        assert client.get("/api/assistant", headers=HEADERS).json()["data"]["voice"] is False


# --- A voz sozinha não aprova ---


@pytest.fixture
def ctx(db: Database, registry: ModuleRegistry, settings: Settings) -> Context:
    ConversationStore.init(db)
    return Context.create(db, settings.zone, FIXED_NOW)


def test_spoken_yes_never_approves(
    ctx: Context,
    registry: ModuleRegistry,
    dispatch: Dispatch,
) -> None:
    dispatch("tarefas", "add", title="Pão")
    jarvis = assistant(registry, use(("tarefas_remover", {"id": 1})), say("Esperando o ok."))
    proposal = jarvis.ask(ctx, "apaga o pão", spoken=True).proposals[0]
    assert jarvis.ask(ctx, "sim", spoken=True).reply == SPOKEN_YES
    status = {p.id: p.status for turn in jarvis.history(ctx) for p in turn.proposals}
    assert status[proposal.id] is ProposalStatus.pending
    assert len(dispatch("tarefas", "listar").data or []) == 1


def test_spoken_no_rejects(ctx: Context, registry: ModuleRegistry, dispatch: Dispatch) -> None:
    dispatch("tarefas", "add", title="Pão")
    jarvis = assistant(registry, use(("tarefas_remover", {"id": 1})), say("Esperando o ok."))
    jarvis.ask(ctx, "apaga o pão", spoken=True)
    assert jarvis.ask(ctx, "não", spoken=True).reply == "Certo, deixei como estava."
