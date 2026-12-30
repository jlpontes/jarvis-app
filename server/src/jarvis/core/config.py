"""Configuração lida das variáveis de ambiente (prefixo JARVIS_) e do arquivo .env."""

import os
from enum import StrEnum
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[4]
# O Jarvis instalado no Mac lê outro arquivo: ~/.jarvis-app/production.env.
ENV_FILE = Path(os.environ.get("JARVIS_ENV_FILE") or REPO_ROOT / ".env")

# Valores de exemplo do .env.example: servem só em desenvolvimento.
EXAMPLE_SECRETS = frozenset({"troque-esta-senha", "troque-este-token", "troque-esta-chave"})
MIN_SECRET_LENGTH = 16


class Environment(StrEnum):
    development = "development"
    production = "production"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="JARVIS_",
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    env: Environment = Environment.development
    data_dir: Path = Path.home() / ".jarvis-app"
    tz: str = "America/Sao_Paulo"
    web_dir: Path = REPO_ROOT / "web" / "dist"
    # Pasta dos backups. Vazio = <data_dir>/backups. No Docker aponta para uma pasta do Mac.
    backup_dir: Path | None = None

    # Cópia cifrada diária fora deste computador (disco externo, pasta de nuvem). Precisa dos dois.
    copy_dir: Path | None = None
    copy_password: SecretStr | None = None

    # Pasta em que a pessoa deixa arquivos para o Jarvis. Vazio = ~/Jarvis-entrada em produção.
    inbox_dir: Path | None = None

    password: SecretStr | None = None
    api_token: SecretStr | None = None
    secret_key: SecretStr | None = None

    # Banco do Jarvis em C++, lido (só leitura) por `jarvis import-cpp-tasks`.
    cpp_db_path: Path = Path.home() / ".jarvis" / "jarvis.db"

    # IA local (Ollama). Sem modelo definido, a conversa fica desligada e o resto funciona igual.
    ai_model: str = ""
    ai_url: str = "http://127.0.0.1:11434"
    # Busca pelo sentido: outro modelo do Ollama, pequeno (622 MB). Sem ele, a busca é por palavras.
    ai_search_model: str = "embeddinggemma"
    # Como o Jarvis chama a pessoa. Fica no .env, não no código.
    owner_name: str = ""

    # As "mãos" no Mac: o programa jarvis-mac, do projeto em C++.
    mac_bin: Path = Path.home() / ".jarvis-app" / "bin" / "jarvis-mac"

    # Voz: o modelo do Whisper que o make install baixa. Sem o arquivo, a voz fica desligada.
    voice_model: Path = Path.home() / ".jarvis-app" / "models" / "ggml-large-v3-turbo-q5_0.bin"

    # Calendários assinados, só leitura: "Pessoal=https://... Faculdade=https://...". O endereço é
    # um segredo: quem o tem lê o calendário inteiro. `make agenda` preenche.
    calendars: SecretStr | None = None

    # Mini-app "Jarvis" que mostra os avisos na tela (o make install cria).
    notifier_app: Path = Path.home() / ".jarvis-app" / "Jarvis.app"
    # Mandar avisos sozinho. Vazio = só em produção: o `make dev` não deve avisar em dobro.
    notices: bool | None = None

    # Buscar o CDI no Banco Central quando houver investimentos. Vazio = só em produção.
    cdi: bool | None = None

    # Cookie só por HTTPS. Vazio = ligado em produção. Desligue apenas quando o Jarvis é
    # aberto em http://localhost, no próprio computador (o Safari recusa o cookie seguro ali).
    cookie_secure: bool | None = None

    @field_validator(
        "data_dir",
        "web_dir",
        "cpp_db_path",
        "backup_dir",
        "copy_dir",
        "inbox_dir",
        "mac_bin",
        "notifier_app",
        "voice_model",
    )
    @classmethod
    def expand_home(cls, value: Path | None) -> Path | None:
        """Aceita `~/...` no .env, como no shell."""
        return value.expanduser() if value is not None else None

    @field_validator("tz")
    @classmethod
    def known_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError(f"fuso horário desconhecido: {value}") from exc
        return value

    @property
    def calendar_feeds(self) -> dict[str, SecretStr]:
        pairs = (self.calendars.get_secret_value() if self.calendars else "").split()
        found = (pair.partition("=") for pair in pairs)
        return {name: SecretStr(url) for name, _, url in found if name and url}

    @property
    def zone(self) -> ZoneInfo:
        return ZoneInfo(self.tz)

    @property
    def db_path(self) -> Path:
        return self.data_dir / "jarvis.db"

    @property
    def backups_path(self) -> Path:
        return self.backup_dir or self.data_dir / "backups"

    @property
    def inbox_path(self) -> Path:
        if self.inbox_dir:
            return self.inbox_dir
        in_use = self.env is Environment.production
        return Path.home() / "Jarvis-entrada" if in_use else self.data_dir / "entrada"

    @property
    def use_notices(self) -> bool:
        return self.env is Environment.production if self.notices is None else self.notices

    @property
    def use_cdi(self) -> bool:
        return self.env is Environment.production if self.cdi is None else self.cdi

    @property
    def use_secure_cookie(self) -> bool:
        if self.cookie_secure is not None:
            return self.cookie_secure
        return self.env is Environment.production

    def secret_problems(self) -> list[str]:
        """O que impede subir em produção: segredo ausente, de exemplo ou curto demais."""
        problems: list[str] = []
        for name in ("password", "api_token", "secret_key"):
            secret: SecretStr | None = getattr(self, name)
            env_name = f"JARVIS_{name.upper()}"
            if secret is None or not secret.get_secret_value():
                problems.append(f"{env_name} não foi definido")
            elif secret.get_secret_value() in EXAMPLE_SECRETS:
                problems.append(f"{env_name} ainda tem o valor de exemplo do .env.example")
            elif len(secret.get_secret_value()) < MIN_SECRET_LENGTH:
                problems.append(f"{env_name} precisa de pelo menos {MIN_SECRET_LENGTH} caracteres")
        return problems


def get_settings() -> Settings:
    return Settings()
