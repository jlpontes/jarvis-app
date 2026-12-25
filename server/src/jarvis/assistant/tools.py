"""Transforma as ações dos módulos em ferramentas para a IA."""

from datetime import date
from decimal import Decimal
from enum import Enum
from typing import Any, cast

from pydantic import BaseModel

from jarvis.assistant.llm import Tool
from jarvis.assistant.prompt import CLEAR
from jarvis.core.module import ActionInfo
from jarvis.core.registry import ModuleRegistry
from jarvis.modules.finance.money import format_brl, to_cents

type ToolMap = dict[str, tuple[str, ActionInfo]]

_LABELS = {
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


def _show(value: object) -> str:
    if value is None:
        return "nenhum"
    if isinstance(value, bool):
        return "sim" if value else "não"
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
        f"{fields[name].title or name}: {_show(getattr(args, name))}"
        for name in fields
        if name in args.model_fields_set and name != "id"
    ]
