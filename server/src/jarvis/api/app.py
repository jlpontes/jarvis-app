"""Aplicação FastAPI: rotas geradas a partir do registry e, em produção, o front compilado."""

import inspect
import logging
from collections.abc import AsyncGenerator, Awaitable, Callable, Generator
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import Depends, FastAPI, Request
from fastapi import Response as HttpResponse
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, JsonValue

from jarvis import __version__
from jarvis.api.auth import Auth, AuthMethod
from jarvis.api.errors import ApiError, install_error_handlers
from jarvis.api.headers import SecurityHeaders
from jarvis.api.limits import BodyLimit
from jarvis.api.loop import Loop
from jarvis.assistant.embed import OllamaEmbedder
from jarvis.assistant.llm import ChatModel, OllamaModel
from jarvis.assistant.models import (
    AskArgs,
    AssistantState,
    DecideAllArgs,
    DecideArgs,
    StopArgs,
    Turn,
    UndoArgs,
    Working,
)
from jarvis.assistant.payslip import Payslip, read_payslip
from jarvis.assistant.receipt import MAX_IMAGE, Receipt, read_receipt
from jarvis.assistant.service import Assistant
from jarvis.assistant.store import ConversationStore
from jarvis.core import backup as backups
from jarvis.core.activity import Source
from jarvis.core.command import Command, ErrorResponse, Response
from jarvis.core.config import Environment, Settings, get_settings
from jarvis.core.database import Database
from jarvis.core.module import ActionInfo, Context
from jarvis.core.registry import ModuleRegistry
from jarvis.modules import build_registry
from jarvis.modules.agenda.module import AgendaModule
from jarvis.modules.inbox.module import InboxModule
from jarvis.modules.investments.module import InvestmentsModule
from jarvis.modules.notices.module import NoticesModule
from jarvis.modules.routine.repository import RoutineRepository
from jarvis.modules.search.module import SearchModule
from jarvis.voice.audio import MAX_BYTES
from jarvis.voice.transcriber import Transcriber, WhisperTranscriber

log = logging.getLogger(__name__)
_TRANSCRIBE = "/api/voice/transcribe"


class Health(BaseModel):
    status: Literal["ok"]
    version: str


class LoginArgs(BaseModel):
    password: str


class Me(BaseModel):
    method: Literal["session", "token"]


class CopyArgs(BaseModel):
    password: str = Field(title="Senha da cópia", max_length=200)


class Transcript(BaseModel):
    text: str  # vazio = não ouvi fala nenhuma


class ActionSchema(BaseModel):
    name: str
    description: str
    text_arg: str | None
    args_schema: dict[str, JsonValue]
    result_schema: dict[str, JsonValue]


class ModuleInfo(BaseModel):
    name: str
    actions: list[ActionSchema]


_ERRORS: dict[int | str, dict[str, Any]] = {
    400: {"model": ErrorResponse, "description": "Entrada inválida ou erro de regra (ok=false)"},
    401: {"model": ErrorResponse, "description": "Sem login"},
}


def _status_for(response: Response[Any]) -> int:
    if response.ok:
        return 200
    return 500 if response.is_internal_error else 400


def _module_info(registry: ModuleRegistry) -> list[ModuleInfo]:
    return [
        ModuleInfo(
            name=module.name,
            actions=[
                ActionSchema(
                    name=info.name,
                    description=info.description,
                    text_arg=info.text_arg,
                    args_schema=info.args.model_json_schema(),
                    result_schema=info.result.json_schema(),
                )
                for info in module.actions()
            ],
        )
        for module in registry.list()
    ]


def _action_endpoint(
    registry: ModuleRegistry,
    module: str,
    info: ActionInfo,
    get_context: Callable[..., Generator[Context]],
    authenticate: Callable[..., AuthMethod],
) -> Callable[..., JSONResponse]:
    """Cria a função de uma rota POST /api/{module}/{action} com o corpo tipado."""

    def endpoint(args: BaseModel, ctx: Context, _auth: AuthMethod) -> JSONResponse:
        # exclude_unset: só os campos enviados (em `editar`, "não mandou" ≠ "mandou null").
        cmd = Command(
            module=module, action=info.name, args=args.model_dump(mode="json", exclude_unset=True)
        )
        response = registry.dispatch(cmd, ctx)
        return JSONResponse(response.model_dump(mode="json"), status_code=_status_for(response))

    # O FastAPI lê os tipos pela assinatura: aqui dizemos qual é o modelo do corpo desta ação.
    kind = inspect.Parameter.POSITIONAL_OR_KEYWORD
    endpoint.__signature__ = inspect.Signature(  # pyright: ignore[reportFunctionMemberAccess]
        [
            inspect.Parameter("args", kind, annotation=info.args),
            inspect.Parameter("ctx", kind, annotation=Context, default=Depends(get_context)),
            inspect.Parameter("_auth", kind, annotation=str, default=Depends(authenticate)),
        ]
    )
    return endpoint


def _strip_422(app: FastAPI) -> None:
    """Nossos erros de validação saem como 400 + Response; tira o 422 padrão do OpenAPI."""
    original = app.openapi

    def openapi() -> dict[str, Any]:
        if app.openapi_schema is not None:
            return app.openapi_schema
        schema = original()
        for path in schema.get("paths", {}).values():
            for operation in path.values():
                operation.get("responses", {}).pop("422", None)
        schemas = schema.get("components", {}).get("schemas", {})
        for name in ("HTTPValidationError", "ValidationError"):
            schemas.pop(name, None)
        app.openapi_schema = schema
        return schema

    app.openapi = openapi


def create_app(
    settings: Settings | None = None,
    registry: ModuleRegistry | None = None,
    model: ChatModel | None = None,
    transcriber: Transcriber | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    meaning = settings.ai_model and settings.ai_search_model
    registry = registry or build_registry(
        settings.mac_bin,
        settings.notifier_app,
        settings.calendar_feeds,
        settings.inbox_path,
        OllamaEmbedder(settings.ai_url, meaning) if meaning else None,
    )
    if model is None and settings.ai_model:
        model = OllamaModel(settings.ai_url, settings.ai_model)
    transcriber = transcriber or WhisperTranscriber(settings.voice_model)
    assistant = Assistant(registry, model, settings.owner_name)

    if settings.env is Environment.production and (problems := settings.secret_problems()):
        raise RuntimeError("Recusando subir em produção: " + "; ".join(problems) + ".")
    if settings.env is Environment.development and settings.secret_problems():
        log.warning("Segredos de exemplo ou ausentes no .env: aceitável só em desenvolvimento.")

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None]:
        with Database.open(settings.db_path) as db:
            registry.init_all(db)  # migrations, uma vez na subida
            ConversationStore.init(db)
            ConversationStore(db).recover()
        auth.load()
        notices, agenda = registry.get("avisos"), registry.get("agenda")
        investments = registry.get("investimentos")
        loops: list[Loop] = []
        if settings.use_notices and isinstance(notices, NoticesModule):
            loops.append(
                Loop("avisos", notices.deliver_due, settings.db_path, settings.zone, every=20)
            )
        if settings.calendar_feeds and isinstance(agenda, AgendaModule):
            loops.append(
                Loop("agenda", agenda.sync, settings.db_path, settings.zone, every=15 * 60)
            )
        if settings.use_cdi and isinstance(investments, InvestmentsModule):
            # Quase sempre só olha o banco: a rede entra uma vez por dia útil.
            loops.append(Loop("cdi", investments.sync, settings.db_path, settings.zone, every=60))
        if isinstance(entrance := registry.get("entrada"), InboxModule):
            loops.append(
                Loop("entrada", entrance.collect, settings.db_path, settings.zone, every=20)
            )
        if meaning and isinstance(search := registry.get("busca"), SearchModule):
            loops.append(Loop("busca", search.keep_up, settings.db_path, settings.zone, every=60))
        for loop in loops:
            loop.start()
        yield
        for loop in loops:
            loop.stop()

    # O Swagger carrega código de um CDN: útil para desenvolver, fora de lugar em produção.
    docs = settings.env is not Environment.production
    app = FastAPI(
        title="Jarvis",
        version=__version__,
        lifespan=lifespan,
        docs_url="/docs" if docs else None,
        redoc_url="/redoc" if docs else None,
        openapi_url="/openapi.json" if docs else None,
    )
    files = {
        f"/api/{module.name}/{info.name}"
        for module in registry.list()
        for info in module.actions()
        if info.args.model_fields.keys() & {"content", "backup"}  # recebem um arquivo
    }
    app.add_middleware(
        BodyLimit,
        large=files | {f"/api/assistant/{n}" for n in ("receipt", "payslip")} | {_TRANSCRIBE},
    )
    app.add_middleware(SecurityHeaders)
    app.add_middleware(GZipMiddleware, minimum_size=1000)  # o celular baixa um terço
    auth = Auth(settings)

    def get_context(request: Request) -> Generator[Context]:
        """Uma conexão por requisição, fechada no fim."""
        by_token = "authorization" in request.headers
        source = Source.shortcut if by_token else Source.screen
        with Database.open(settings.db_path) as db:
            yield Context.create(db, settings.zone, source=source)

    authenticate = auth.authenticate

    @app.get("/api/health", operation_id="health", tags=["sistema"])
    def health() -> Health:
        return Health(status="ok", version=__version__)

    @app.post(
        "/api/login",
        operation_id="login",
        tags=["sessão"],
        responses={
            401: {"model": ErrorResponse, "description": "Senha incorreta"},
            429: {"model": ErrorResponse, "description": "Muitas tentativas"},
        },
    )
    def login(args: LoginArgs, request: Request, response: HttpResponse) -> Response[None]:
        ip = request.client.host if request.client else "desconhecido"
        if (wait := auth.limiter.retry_after(ip)) is not None:
            minutes = max(1, round(wait / 60))
            raise ApiError(
                429,
                f"Muitas tentativas erradas. Tente de novo em {minutes} min.",
                {"Retry-After": str(wait)},
            )
        if not auth.check_password(args.password):
            auth.limiter.fail(ip)
            raise ApiError(401, "Senha incorreta.")
        auth.limiter.reset(ip)
        auth.start_session(response)
        return Response.success("Login feito.", None)

    @app.post("/api/logout", operation_id="logout", tags=["sessão"])
    def logout(request: Request, response: HttpResponse) -> Response[None]:
        auth.end_session(request, response)
        return Response.success("Você saiu.", None)

    @app.post("/api/logout/all", operation_id="logout_all", tags=["sessão"], responses=_ERRORS)
    def logout_all(
        response: HttpResponse, _: Annotated[AuthMethod, Depends(authenticate)]
    ) -> Response[None]:
        """Para um aparelho perdido: todos precisam da senha de novo, inclusive este."""
        auth.end_all_sessions(response)
        return Response.success("Você saiu de todos os aparelhos.", None)

    @app.get("/api/me", operation_id="me", tags=["sessão"], responses=_ERRORS)
    def me(method: Annotated[AuthMethod, Depends(authenticate)]) -> Response[Me]:
        return Response.success("Logado.", Me(method=method))

    @app.get("/api/modules", operation_id="modules", tags=["sistema"], responses=_ERRORS)
    def modules(_: Annotated[AuthMethod, Depends(authenticate)]) -> Response[list[ModuleInfo]]:
        return Response.success("Módulos disponíveis.", _module_info(registry))

    @app.post(
        "/api/copy",
        operation_id="copy",
        tags=["sistema"],
        response_class=HttpResponse,
        responses={
            **_ERRORS,
            200: {
                "description": "O banco inteiro, cifrado com a senha",
                "content": {
                    "application/octet-stream": {"schema": {"type": "string", "format": "binary"}}
                },
            },
        },
    )
    def copy(args: CopyArgs, _: Annotated[AuthMethod, Depends(authenticate)]) -> HttpResponse:
        """A cópia cifrada, para guardar fora deste computador. A senha não fica guardada aqui."""
        blob = backups.sealed_copy(settings.db_path, args.password)
        name = backups.sealed_name(datetime.now(settings.zone))
        return HttpResponse(
            blob,
            media_type="application/octet-stream",
            headers={"Content-Disposition": f'attachment; filename="{name}"'},
        )

    @app.get("/api/assistant", operation_id="assistant", tags=["assistente"], responses=_ERRORS)
    def assistant_state(
        ctx: Annotated[Context, Depends(get_context)],
        _: Annotated[AuthMethod, Depends(authenticate)],
    ) -> Response[AssistantState]:
        state = AssistantState(
            enabled=assistant.enabled,
            voice=assistant.enabled and transcriber.available,
            turns=assistant.history(ctx),
        )
        return Response.success("Conversa.", state)

    @app.post(
        "/api/assistant", operation_id="assistant_ask", tags=["assistente"], responses=_ERRORS
    )
    def assistant_ask(
        args: AskArgs,
        ctx: Annotated[Context, Depends(get_context)],
        _: Annotated[AuthMethod, Depends(authenticate)],
    ) -> Response[Turn]:
        turn = assistant.ask(ctx, args.text, spoken=args.spoken)
        return Response.success(turn.reply, turn)

    @app.get(
        "/api/assistant/working",
        operation_id="assistant_working",
        tags=["assistente"],
        responses=_ERRORS,
    )
    def assistant_working(
        _: Annotated[AuthMethod, Depends(authenticate)],
    ) -> Response[list[Working]]:
        """O que o Jarvis está respondendo agora. A tela lê isto enquanto espera."""
        return Response.success("Em andamento.", assistant.working())

    @app.post(
        "/api/assistant/stop",
        operation_id="assistant_stop",
        tags=["assistente"],
        responses=_ERRORS,
    )
    def assistant_stop(
        args: StopArgs, _: Annotated[AuthMethod, Depends(authenticate)]
    ) -> Response[None]:
        """Para no próximo ponto seguro: a ação que já começou termina, e nada mais é feito."""
        found = assistant.stop(args.turn_id)
        return Response.success("Parando." if found else "Já tinha terminado.", None)

    @app.post(
        "/api/assistant/decide",
        operation_id="assistant_decide",
        tags=["assistente"],
        responses=_ERRORS,
    )
    def assistant_decide(
        args: DecideArgs,
        ctx: Annotated[Context, Depends(get_context)],
        _: Annotated[AuthMethod, Depends(authenticate)],
    ) -> Response[Turn]:
        turn = assistant.decide(ctx, args.proposal_id, args.approve)
        return Response.success("Aprovado." if args.approve else "Recusado.", turn)

    @app.post(
        "/api/assistant/decide_all",
        operation_id="assistant_decide_all",
        tags=["assistente"],
        responses=_ERRORS,
    )
    def assistant_decide_all(
        args: DecideAllArgs,
        ctx: Annotated[Context, Depends(get_context)],
        _: Annotated[AuthMethod, Depends(authenticate)],
    ) -> Response[Turn]:
        turn = assistant.decide_all(ctx, args.turn_id, args.approve)
        return Response.success("Respondido.", turn)

    @app.post(
        "/api/assistant/undo",
        operation_id="assistant_undo",
        tags=["assistente"],
        responses=_ERRORS,
    )
    def assistant_undo(
        args: UndoArgs,
        ctx: Annotated[Context, Depends(get_context)],
        _: Annotated[AuthMethod, Depends(authenticate)],
    ) -> Response[Turn]:
        """Desfaz algo que o Jarvis fez sozinho nesta conversa, até um dia depois."""
        message, turn = assistant.undo(ctx, args.turn_id, args.position)
        return Response.success(message, turn)

    @app.post(
        "/api/assistant/clear",
        operation_id="assistant_clear",
        tags=["assistente"],
        responses=_ERRORS,
    )
    def assistant_clear(
        ctx: Annotated[Context, Depends(get_context)],
        _: Annotated[AuthMethod, Depends(authenticate)],
    ) -> Response[None]:
        assistant.clear(ctx)
        return Response.success("Conversa apagada.", None)

    @app.post("/api/voice/prepare", operation_id="voice_prepare", tags=["voz"], responses=_ERRORS)
    def voice_prepare(_: Annotated[AuthMethod, Depends(authenticate)]) -> Response[None]:
        """O microfone abriu: carrega os modelos enquanto a pessoa fala."""
        transcriber.prepare()
        if isinstance(model, OllamaModel):
            model.prepare()
        return Response.success("Ouvindo.", None)

    def body_up_to(limit: int, too_big: str) -> Callable[..., Awaitable[bytes]]:
        """O corpo da requisição, sem nunca guardar mais que o limite na memória."""

        async def read(request: Request, _: Annotated[AuthMethod, Depends(authenticate)]) -> bytes:
            body = bytearray()
            async for chunk in request.stream():
                body += chunk
                if len(body) > limit:
                    raise ApiError(400, too_big)
            return bytes(body)

        return read

    read_audio = body_up_to(MAX_BYTES, "Áudio longo demais: fale por até um minuto.")
    read_image = body_up_to(MAX_IMAGE, "Arquivo grande demais: o limite é 8 MB.")

    @app.post(
        "/api/assistant/receipt",
        operation_id="assistant_receipt",
        tags=["assistente"],
        responses=_ERRORS,
        openapi_extra={
            "requestBody": {
                "required": True,
                "content": {"image/jpeg": {"schema": {"type": "string", "format": "binary"}}},
            }
        },
    )
    async def assistant_receipt(
        image: Annotated[bytes, Depends(read_image)],
        ctx: Annotated[Context, Depends(get_context)],
    ) -> Response[Receipt]:
        """Só lê e sugere: quem grava é a pessoa, com o Salvar do formulário."""
        if model is None:
            raise ApiError(400, "A IA local está desligada.")
        receipt = await run_in_threadpool(read_receipt, ctx, model, image)
        return Response.success("Confira antes de salvar.", receipt)

    @app.post(
        "/api/assistant/payslip",
        operation_id="assistant_payslip",
        tags=["assistente"],
        responses=_ERRORS,
        openapi_extra={
            "requestBody": {
                "required": True,
                "content": {
                    kind: {"schema": {"type": "string", "format": "binary"}}
                    for kind in ("application/pdf", "image/jpeg")
                },
            }
        },
    )
    async def assistant_payslip(data: Annotated[bytes, Depends(read_image)]) -> Response[Payslip]:
        """Só lê e sugere, como o comprovante."""
        if model is None:
            raise ApiError(400, "A IA local está desligada: preencha o salário à mão.")
        payslip = await run_in_threadpool(read_payslip, model, data)
        return Response.success("Confira antes de salvar.", payslip)

    @app.post(
        _TRANSCRIBE,
        operation_id="voice_transcribe",
        tags=["voz"],
        responses=_ERRORS,
        openapi_extra={
            "requestBody": {
                "required": True,
                "content": {"audio/wav": {"schema": {"type": "string", "format": "binary"}}},
            }
        },
    )
    async def voice_transcribe(
        audio: Annotated[bytes, Depends(read_audio)],
        ctx: Annotated[Context, Depends(get_context)],
    ) -> Response[Transcript]:
        # As palavras da casa ajudam o Whisper: "HQ" e "Jarvis" não são do dia a dia dele.
        names = [habit.name for habit in RoutineRepository(ctx.db).habits()]
        hint = ", ".join(["Jarvis", "rotina", "tarefa", *names]) + "."
        text = await run_in_threadpool(transcriber.transcribe, audio, hint)
        return Response.success(text or "Não ouvi nada.", Transcript(text=text))

    args_models: dict[str, type[BaseModel]] = {
        "/api/copy": CopyArgs,
        "/api/assistant": AskArgs,
        "/api/assistant/decide": DecideArgs,
        "/api/assistant/decide_all": DecideAllArgs,
        "/api/assistant/stop": StopArgs,
        "/api/assistant/undo": UndoArgs,
    }
    for module in registry.list():
        for info in module.actions():
            path = f"/api/{module.name}/{info.name}"
            args_models[path] = info.args
            app.add_api_route(
                path,
                _action_endpoint(registry, module.name, info, get_context, authenticate),
                methods=["POST"],
                operation_id=f"{module.name}_{info.name}",
                summary=info.description,
                tags=[module.name],
                response_model=Response[info.result_type],
                responses=_ERRORS,
            )

    # Rota desconhecida em /api responde 404 em JSON, e não com o index.html do front.
    @app.api_route(
        "/api/{path:path}",
        methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        include_in_schema=False,
    )
    def api_not_found(path: str) -> None:
        module, _, action = path.partition("/")
        if module and action and "/" not in action:  # parece /api/{modulo}/{acao}
            if not registry.has(module):
                raise ApiError(404, f"Módulo desconhecido: {module}")
            raise ApiError(404, f"Ação desconhecida: {module} {action}")
        raise ApiError(404, "Rota não encontrada.")

    install_error_handlers(app, args_models)
    _strip_422(app)

    if settings.env is Environment.production:
        # Navegação do navegador (Accept: text/html) em rota desconhecida recebe o index.html.
        app.frontend("/", directory=settings.web_dir, fallback="index.html", check_dir=True)

    return app
