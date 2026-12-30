"""Transforma as ações dos módulos em ferramentas para a IA."""

import re
from datetime import date
from decimal import Decimal
from enum import Enum
from typing import Any, cast, get_args

from pydantic import BaseModel
from pydantic.fields import FieldInfo

from jarvis.assistant.llm import Tool
from jarvis.assistant.prompt import CLEAR
from jarvis.core.module import ActionInfo
from jarvis.core.registry import ModuleRegistry
from jarvis.modules.finance.money import format_brl, to_cents
from jarvis.modules.goals.models import BARE
from jarvis.modules.investments.models import PERCENT

type ToolMap = dict[str, tuple[str, ActionInfo]]

_LABELS = {
    **{"check": "só feito ou não", "minutes": "minutos", "pages": "páginas"},
    "low": "baixa",
    "medium": "média",
    "high": "alta",
    "expense": "gasto",
    "income": "receita",
}


def tool_map(registry: ModuleRegistry) -> ToolMap:
    """Nome da ferramenta → (módulo, ação). Módulos indisponíveis nem aparecem para a IA."""
    return {
        f"{module.name}_{info.name}": (module.name, info)
        for module in registry.list()
        if module.available()
        for info in module.actions()
        if info.for_ai
    }


def _simplify(schema: dict[str, Any], defs: dict[str, Any]) -> dict[str, Any]:
    """Deixa só o que um modelo local entende bem: tipo, opções e descrição."""
    if "$ref" in schema:
        target = defs[str(schema["$ref"]).rsplit("/", 1)[-1]]
        schema = {**target, **{k: v for k, v in schema.items() if k != "$ref"}}
    options = cast(list[dict[str, Any]], schema.get("anyOf") or [])
    if options:
        first = next(o for o in options if o.get("type") != "null")
        rest = {k: v for k, v in schema.items() if k != "anyOf"}
        return _simplify({**first, **rest}, defs)
    simple: dict[str, Any] = {"type": schema.get("type", "string")}
    if "enum" in schema:
        simple["enum"] = schema["enum"]
    notes = [str(schema[key]) for key in ("title", "description") if schema.get(key)]
    if schema.get("format") == "date":
        notes.append("AAAA-MM-DD")
    if notes:
        simple["description"] = ". ".join(notes)
    return simple


def tool_schema(name: str, info: ActionInfo) -> Tool:
    schema = info.args.model_json_schema()
    defs: dict[str, Any] = schema.get("$defs", {})
    properties: dict[str, Any] = schema.get("properties", {})
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": info.description,
            "parameters": {
                "type": "object",
                "properties": {k: _simplify(v, defs) for k, v in properties.items()},
                "required": schema.get("required", []),
            },
        },
    }


def clean_arguments(arguments: dict[str, Any]) -> dict[str, Any]:
    """Modelos locais mandam null ou "" no que não sabem: isso é "não falei", não "apague"."""
    cleaned: dict[str, Any] = {}
    for key, value in arguments.items():
        if value is None or value == "":
            continue
        cleaned[key] = None if value == CLEAR else value
    return cleaned


def _marked(field: FieldInfo, mark: str) -> bool:
    # Em `Percent | None`, a marca fica numa das opções, e não no campo.
    inside = [found for option in get_args(field.annotation) for found in get_args(option)]
    return mark in field.metadata or mark in inside


def _show(value: object, percent: bool = False, bare: bool = False) -> str:
    if value is None:
        return "nenhum"
    if isinstance(value, bool):
        return "sim" if value else "não"
    if isinstance(value, Decimal) and percent:
        return f"{value.normalize():f}%".replace(".", ",")
    if isinstance(value, Decimal) and bare:
        return format_brl(to_cents(value)).removeprefix("R$ ").removesuffix(",00")
    if isinstance(value, Decimal):
        return format_brl(to_cents(value))
    if isinstance(value, Enum):
        return _LABELS.get(str(value.value), str(value.value))
    if isinstance(value, date):
        return f"{value:%d/%m/%Y}"
    return str(value)


def describe_changes(args: BaseModel) -> list[str]:
    """ "Prazo: 20/11/2026" para cada campo enviado, menos o id."""
    fields = type(args).model_fields
    return [
        f"{field.title or name}: "
        + _show(getattr(args, name), _marked(field, PERCENT), _marked(field, BARE))
        for name, field in fields.items()
        if name in args.model_fields_set and name not in ("id", "goal")
    ]


# A descrição de uma ação ensina a IA; o cartão fala com a pessoa. Aqui, só onde a primeira parte
# da descrição não serve de título.
CARD_TITLES = {
    "agenda.faltar": "Registra uma falta",
    "avisos.configurar": "Muda os avisos do dia",
    "financas.add": "Registra um lançamento",
    "investimentos.atualizar": "Atualiza o saldo de um investimento",
    "investimentos.corrigir_movimento": "Corrige um aporte ou uma retirada",
    "investimentos.movimentar": "Registra um aporte ou uma retirada",
    "investimentos.novo": "Cadastra um investimento",
    "mac.volume": "Muda o volume do Mac",
    "metas.anotar": "Anota o andamento de uma meta",
    "metas.criar": "Cria uma meta",
    "metas.mudar": "Muda uma meta",
    "metas.passo": "Põe um passo numa meta",
    "planejamento.atualizar_liberdade": "Atualiza a meta de liberdade",
    "planejamento.nova_conta": "Cadastra uma conta ou receita fixa",
    "planejamento.pagar_conta": "Marca uma conta fixa como paga",
    "salario.definir": "Guarda o salário bruto e os descontos",
    "salario.mes": "Anota as horas ou o valor real do salário",
    "rotina.corrigir": "Corrige o registro de um hábito",
    "rotina.lembrar": "Muda o aviso de um hábito",
    "rotina.meta": "Muda a meta de um hábito",
    "rotina.novo_habito": "Cria um hábito na rotina",
    "rotina.modo": "Muda o modo do dia",
    "rotina.registrar": "Registra um hábito",
}
# O que cada consulta olha, para a pessoa saber de onde veio a resposta.
SOURCES = {
    "agenda.faltas": "as faltas",
    "agenda.ver": "a agenda",
    "aprendizado.buscar": "suas anotações de estudo",
    "avisos.configuracao": "a configuração dos avisos",
    "avisos.resumo": "o resumo do dia",
    "busca.sentido": "tudo o que você escreveu",
    "evolucao.ver": "os seus últimos meses",
    "faturas.resumo": "a fatura do cartão",
    "financas.buscar": "seus lançamentos",
    "financas.categorias": "as categorias",
    "financas.listar": "seus lançamentos",
    "financas.resumo": "o resumo do mês",
    "inicio.passos": "o que falta configurar",
    "investimentos.juros": "o rendimento dos investimentos",
    "investimentos.resumo": "os investimentos",
    "memoria.listar": "o que você me pediu para lembrar",
    "metas.listar": "as metas",
    "mes.resumo": "o mês inteiro",
    "planejamento.panorama": "limites e contas fixas",
    "plano.dia": "seu dia",
    "plano.estudos": "suas provas e horas livres",
    "previsao.sobra": "a previsão do mês",
    "revisao.historico": "as revisões passadas",
    "revisao.semana": "a revisão da semana",
    "rotina.dia": "a rotina do dia",
    "rotina.semana": "os hábitos da semana",
    "salario.ver": "o salário",
    "sugestoes.listar": "as sugestões",
    "tarefas.listar": "as tarefas",
    "treino.resumo": "os treinos",
}
_LOUD = re.compile(r"\b[A-ZÀ-Ú]{4,}\b")


def card_title(module: str, action: str, description: str) -> str:
    """ "Marca um compromisso na agenda: consulta, aula..." → "Marca um compromisso na agenda"."""
    if title := CARD_TITLES.get(f"{module}.{action}"):
        return title
    first = re.split(r"\s*[:.(“]", description, maxsplit=1)[0].strip().rstrip(",")
    return _LOUD.sub(lambda word: word[0].lower(), first)
