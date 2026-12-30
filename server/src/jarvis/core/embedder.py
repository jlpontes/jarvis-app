"""O contrato de quem transforma um texto em números que guardam o sentido dele."""

from collections.abc import Sequence
from typing import Protocol

type Vector = Sequence[float]


class Embedder(Protocol):
    """Textos de sentido parecido viram listas de números parecidas. Nos testes, uma versão falsa
    cumpre este contrato."""

    @property
    def name(self) -> str:
        """O modelo. Os números de um não servem para outro."""
        ...

    @property
    def ready(self) -> bool:
        """Já respondeu, e a última resposta deu certo?"""
        ...

    def texts(self, texts: Sequence[str]) -> list[Vector]:
        """Os textos guardados. Lança JarvisError se o modelo não responde."""
        ...

    def question(self, text: str) -> Vector:
        """O que a pessoa procura. Lança JarvisError se o modelo não responde."""
        ...
