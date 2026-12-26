"""Uma IA de mentira para o Playwright: respostas fixas, no formato do Ollama.

O teste cobre o caminho inteiro (tela, API, banco, cartões) sem baixar um modelo de vários GB.
"""

import json
import os
from http.server import BaseHTTPRequestHandler
from socketserver import TCPServer
from typing import Any


def reply(messages: list[dict[str, Any]]) -> dict[str, Any]:
    last = messages[-1]
    if last.get("images"):
        read = {
            "comprovante": True,
            "valor": "47,80",
            "data": "",
            "lugar": "PADARIA DO SOL LTDA",
            "entrou": "",
        }
        return {"content": json.dumps(read)}
    if last["role"] == "tool":
        waiting = "esperando o ok" in last["content"]
        return {"content": "É só aprovar no cartão." if waiting else "Feito."}
    text = last["content"].lower()
    if "gastei" in text:
        args = {"description": "almoço", "amount": 32.5, "category": "alimentação"}
        return {"tool_calls": [{"function": {"name": "financas_add", "arguments": args}}]}
    if "apaga" in text:
        return {"tool_calls": [{"function": {"name": "financas_remover", "arguments": {"id": 1}}}]}
    return {"content": "Às ordens."}


class Handler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        body = json.loads(self.rfile.read(int(self.headers["content-length"])))
        message = {"role": "assistant", "content": "", **reply(body["messages"])}
        payload = json.dumps({"message": message}).encode()
        self.send_response(200)
        self.send_header("content-length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format: str, *args: object) -> None:
        pass


# TCPServer, e não HTTPServer: este procura o nome da máquina na rede ao subir, o que pode levar
# vários segundos.
TCPServer.allow_reuse_address = True
TCPServer(("127.0.0.1", int(os.environ["FAKE_OLLAMA_PORT"])), Handler).serve_forever()
