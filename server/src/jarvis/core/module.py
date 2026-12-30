"""Módulo, ações e contexto (equivalem a IModule e ActionInfo do C++)."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any, ClassVar
from zoneinfo import ZoneInfo

from pydantic import BaseModel, TypeAdapter, ValidationError

from jarvis.core.activity import Source
from jarvis.core.command import Command, Response
from jarvis.core.database import Database
from jarvis.core.errors import JarvisError, friendly_validation_message


@dataclass(frozen=True)
class Context:
    """O que cada chamada recebe: a conexão desta requisição e o "agora"."""

    db: Database
    now: datetime  # sempre em UTC
    tz: ZoneInfo
    source: Source = Source.screen  # por onde o pedido chegou, para o registro de atividades

    @classmethod
    def create(
        cls,
        db: Database,
        tz: ZoneInfo,
        now: datetime | None = None,
        source: Source = Source.screen,
    ) -> Context:
        return cls(db=db, now=now or datetime.now(UTC), tz=tz, source=source)

    @property
    def today(self) -> date:
        """A data de hoje no fuso da pessoa (JARVIS_TZ), não em UTC."""
        return self.local_now.date()

    @property
    def local_now(self) -> datetime:
        """O relógio da pessoa (JARVIS_TZ)."""
        return self.now.astimezone(self.tz)


# Recebe o resultado da ação e devolve o comando que a desfaz (None = não há o que desfazer).
type Undo = Callable[[Any], Command | None]
type ActionHandler = Callable[[Any, Context, Any], Response[Any]]


@dataclass(frozen=True)
class ActionInfo:
    """Descrição de uma ação. Daqui saem a rota HTTP, os tipos do web, o help e (M5) a IA."""

    name: str
    description: str
    args: type[BaseModel]
    result: TypeAdapter[Any]
    result_type: Any  # o tipo em si (ex.: Task, list[Task]), para montar Response[...]
    text_arg: str | None
    # A IA pode executar sozinha (False) ou só propor e esperar o ok da pessoa (True)?
    needs_ok: bool
    # Só consulta, sem mudar nada? Serve para conferir a IA quando ela diz que fez algo.
    reads: bool
    for_ai: bool  # False: só telas e terminal usam; a IA nem vê
    handler: ActionHandler


@dataclass(frozen=True)
class FollowUp:
    """O que dá para fazer com o resultado de uma consulta. Só acontece com o ok da pessoa."""

    command: Command
    title: str
    target: str
    changes: list[str]


_ACTION_ATTR = "__jarvis_action__"


def action(
    name: str,
    description: str,
    *,
    args: type[BaseModel],
    result: Any,
    text_arg: str | None = None,
    needs_ok: bool = True,
    reads: bool = False,
    for_ai: bool = True,
) -> Callable[[ActionHandler], ActionHandler]:
    """Marca um método do módulo como ação. O método recebe (ctx, args) já validados.

    `needs_ok` vale só para a IA e nasce ligado: quem esquece de pensar no assunto fica com o
    lado seguro. Desligue apenas em ações que consultam ou criam.
    """
    if text_arg is not None and text_arg not in args.model_fields:
        raise ValueError(f"text_arg '{text_arg}' não é um campo de {args.__name__}")

    def decorate(fn: ActionHandler) -> ActionHandler:
        info = ActionInfo(
            name=name,
            description=description,
            args=args,
            result=TypeAdapter(result),
            result_type=result,
            text_arg=text_arg,
            needs_ok=needs_ok,
            reads=reads,
            for_ai=for_ai,
            handler=fn,
        )
        setattr(fn, _ACTION_ATTR, info)
        return fn

    return decorate


class Module:
    """Contrato de todo módulo. Subclasses definem `name` e métodos com `@action`."""

    name: ClassVar[str]
    # O que se escreve aqui é íntimo: o registro de atividades mostra estas frases, por ação, e
    # nunca o texto da pessoa. Vazio = nada de íntimo.
    private: ClassVar[Mapping[str, str]] = {}

    def init(self, db: Database) -> None:
        """Chamado uma vez na inicialização (migrations). Padrão: nada."""

    def available(self) -> bool:
        """False esconde o módulo da IA (ex.: falta um programa externo). Padrão: disponível."""
        return True

    def ai_context(self, ctx: Context) -> str | None:
        """O que a IA deve saber antes de responder, em uma linha. None = nada a dizer.

        Um modelo local esquece de consultar; o que já vem escrito ele usa.
        """
        return None

    def outside_texts(self, ctx: Context) -> list[str]:
        """O que outras pessoas escreveram e a IA pode ler, como o título de um convite. Serve para
        recusar uma gravação que saiu dali, e não do que a pessoa pediu."""
        return []

    def describe_target(self, ctx: Context, args: Any) -> str | None:
        """O item que `args` vai mudar, para a pessoa conferir antes de dar o ok.

        Lança JarvisError se o item não existe. None quando a ação não aponta para um item.
        """
        return None

    def pin(self, ctx: Context, args: Any, sent: dict[str, Any]) -> dict[str, Any]:
        """`sent` com o número do item no lugar do nome, para o ok valer só para ele."""
        return sent

    def follow_up(self, ctx: Context, action: str, data: Any) -> FollowUp | None:
        """Um cartão que acompanha a resposta de uma consulta da IA. É o código que o monta, com o
        resultado de verdade: não depende de a IA lembrar nem de ela copiar direito."""
        return None

    def undo_for(self, ctx: Context, action: str, args: Any) -> Undo | None:
        """Como desfazer o que a IA vai fazer sozinha. Chamado ANTES da ação, para o módulo ver
        como estava. None = esta ação não se desfaz com um toque."""
        return None

    def state_of(self, ctx: Context, undo: Command) -> dict[str, Any] | None:
        """Como está agora o que `undo` vai desfazer. Se mudou desde a ação, nada é desfeito: a
        pessoa pode ter corrigido, concluído ou ligado aquilo a outra coisa. None = sumiu."""
        return {}

    def actions(self) -> list[ActionInfo]:
        """As ações declaradas com @action, na ordem em que aparecem na classe."""
        found: list[ActionInfo] = []
        for klass in reversed(type(self).__mro__):
            for attr in vars(klass).values():
                info = getattr(attr, _ACTION_ATTR, None)
                if isinstance(info, ActionInfo):
                    found.append(info)
        return found

    def find_action(self, name: str) -> ActionInfo | None:
        return next((info for info in self.actions() if info.name == name), None)

    def handle(self, ctx: Context, cmd: Command) -> Response[Any]:
        """Acha a ação pelo nome, valida os argumentos e chama o método."""
        info = self.find_action(cmd.action)
        if info is None:
            return Response.error(f"Ação desconhecida: {cmd.action}")
        try:
            args = info.args.model_validate(cmd.args)
        except ValidationError as exc:
            raise JarvisError(friendly_validation_message(exc.errors(), info.args)) from exc
        return info.handler(self, ctx, args)
