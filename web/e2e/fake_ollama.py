"""Uma IA de mentira para o Playwright: respostas fixas, no formato do Ollama.

O teste cobre o caminho inteiro (tela, API, banco, cartões) sem baixar um modelo de vários GB.
"""

import json
import os
import select
from contextlib import suppress
from http.server import BaseHTTPRequestHandler
from socketserver import ThreadingTCPServer
from typing import Any


def slow(messages: list[dict[str, Any]]) -> bool:
    """ "devagar" na pergunta: olha as tarefas e demora a responder, para dar tempo de parar."""
    asked = [m["content"] for m in messages if m["role"] == "user"]
    return "devagar" in asked[-1].lower()


def reply(messages: list[dict[str, Any]]) -> dict[str, Any]:
    last = messages[-1]
    if last.get("images") and "holerite: true" in last["content"]:
        slip = {
            "holerite": True,
            "deitada": False,
            "mes": "11/2026",
            "salario_base": "6.500,00",
            "horas_mes": "200",
            "vencimentos": [{"nome": "Salário mensal", "valor": "6.500,00"}],
            "descontos": [
                {"nome": "INSS", "valor": "718,42"},
                {"nome": "IRRF", "valor": "561,20"},
                {"nome": "Previdência privada", "valor": "325,00"},
            ],
            "total_vencimentos": "6.500,00",
            "total_descontos": "1.604,62",
            "liquido": "4.895,38",
        }
        return {"content": json.dumps(slip)}
    if last.get("images"):
        read = {
            "comprovante": True,
            "valor": "47,80",
            "data": "",
            "lugar": "PADARIA DO SOL LTDA",
            "entrou": "",
        }
        return {"content": json.dumps(read)}
    if slow(messages) and last["role"] == "tool":
        return {"content": "Terminei com calma."}
    if last["role"] == "tool":
        waiting = "esperando o ok" in last["content"]
        return {"content": "É só aprovar no cartão." if waiting else "Feito."}
    text = last["content"].lower()
    if slow(messages):
        return {"tool_calls": [{"function": {"name": "tarefas_listar", "arguments": {}}}]}
    if "limite de" in text:
        limits = [{"category": "lazer", "limit": 400}, {"category": "saúde", "limit": 300}]
        name = "planejamento_definir_orcamento"
        return {"tool_calls": [{"function": {"name": name, "arguments": a}} for a in limits]}
    if "gastei" in text:
        args = {"description": "almoço", "amount": 32.5, "category": "alimentação"}
        return {"tool_calls": [{"function": {"name": "financas_add", "arguments": args}}]}
    if "apaga" in text:
        return {"tool_calls": [{"function": {"name": "financas_remover", "arguments": {"id": 1}}}]}
    return {"content": "Às ordens."}


# O "sentido" de mentira: um número por assunto, e o último para quem não fala de nenhum.
SUBJECTS = [("dormi mal", "noite ruim"), ("alergia", "nao posso comer", "não posso comer")]


def meaning(text: str) -> list[float]:
    found = [float(any(word in text.lower() for word in words)) for words in SUBJECTS]
    question = text.startswith("task: search result")
    return [*found, 0.0 if any(found) or question else 1.0]


class Handler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        body = json.loads(self.rfile.read(int(self.headers["content-length"])))
        if self.path == "/api/embed":
            vectors = [meaning(text) for text in body["input"]]
            return self.answer(json.dumps({"embeddings": vectors}).encode())
        message = {"role": "assistant", "content": "", **reply(body["messages"])}
        payload = json.dumps({"message": message}).encode()
        if slow(body["messages"]) and body["messages"][-1]["role"] == "tool":
            select.select([self.connection], [], [], 3)  # acorda antes se o Jarvis desligar
        with suppress(OSError):  # desligou: ninguém espera a resposta
            self.answer(payload)

    def answer(self, payload: bytes) -> None:
        self.send_response(200)
        self.send_header("content-length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format: str, *args: object) -> None:
        pass


# Não é HTTPServer porque este procura o nome da máquina na rede ao subir, o que pode levar vários
# segundos.
ThreadingTCPServer.allow_reuse_address = True
ThreadingTCPServer.daemon_threads = True
ThreadingTCPServer(("127.0.0.1", int(os.environ["FAKE_OLLAMA_PORT"])), Handler).serve_forever()
