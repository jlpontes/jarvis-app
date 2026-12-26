"""Formas de dados do módulo mac. Quem confere as regras de verdade é o jarvis-mac, em C++."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NoArgs(_Args):
    pass


class OpenAppArgs(_Args):
    app: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=60),
        Field(title="Aplicativo"),
    ]


class VolumeArgs(_Args):
    """Sem nada, só mostra o volume atual."""

    level: Annotated[int | None, Field(title="Volume", ge=0, le=100, description="0 a 100")] = None
    muted: Annotated[bool | None, Field(title="Mudo")] = None


class NotifyArgs(_Args):
    title: Annotated[str, StringConstraints(min_length=1, max_length=60), Field(title="Título")]
    text: Annotated[str, StringConstraints(min_length=1, max_length=400), Field(title="Texto")]


class OpenedApp(BaseModel):
    app: str


class Volume(BaseModel):
    level: int
    muted: bool


class Battery(BaseModel):
    percent: int
    charging: bool
    plugged_in: bool
