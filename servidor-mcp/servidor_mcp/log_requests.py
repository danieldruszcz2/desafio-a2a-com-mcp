"""Wrapper ASGI que registra no stderr uma linha por request MCP, inclusive os rejeitados.

Fica por fora do app do SDK: os requests recusados na validação do envelope nunca chegam aos
hooks internos, e mesmo assim precisam aparecer no log. O wrapper só observa, nunca rejeita, e
nunca escreve o corpo nem o valor do requestState.
"""

import json
import sys


def _campo(valor: object) -> str:
    if valor is None:
        return "-"
    texto = str(valor)
    # Valores com espaço ou caractere de controle saem entre aspas e escapados, para que um
    # request não consiga quebrar a linha ou forjar outra.
    if texto and texto.isprintable() and " " not in texto:
        return texto
    return json.dumps(texto)


def _linha(corpo: bytes) -> str:
    try:
        mensagem = json.loads(corpo)
    except ValueError:
        mensagem = None
    if not isinstance(mensagem, dict):
        return "mcp corpo-invalido"

    params = mensagem.get("params")
    if not isinstance(params, dict):
        params = {}
    meta = params.get("_meta")
    if not isinstance(meta, dict):
        meta = {}

    metodo = mensagem.get("method")
    if metodo == "tools/call":
        alvo = params.get("name")
    elif metodo == "resources/read":
        alvo = params.get("uri")
    else:
        alvo = None
    traceparent = meta.get("traceparent")

    return (
        f"mcp method={_campo(metodo)} id={_campo(mensagem.get('id'))} alvo={_campo(alvo)}"
        f" traceparent={'ausente' if traceparent is None else _campo(traceparent)}"
        f" retry={'sim' if 'requestState' in params else 'nao'}"
    )


def log_requests(app):
    async def envolvido(scope, receive, send):
        if scope["type"] != "http" or scope.get("method") != "POST":
            await app(scope, receive, send)
            return

        partes = []
        pendente = None
        while True:
            mensagem = await receive()
            if mensagem["type"] != "http.request":
                # O cliente desconectou antes do fim do corpo: a mensagem é repassada ao app.
                pendente = mensagem
                break
            partes.append(mensagem.get("body", b""))
            if not mensagem.get("more_body", False):
                break
        corpo = b"".join(partes)

        print(_linha(corpo), file=sys.stderr, flush=True)

        fila = [{"type": "http.request", "body": corpo, "more_body": False}]
        if pendente is not None:
            fila.append(pendente)

        async def receive_reinjetado():
            if fila:
                return fila.pop(0)
            return await receive()

        await app(scope, receive_reinjetado, send)

    return envolvido
