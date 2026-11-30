"""Spike: sobe o servidor MCP da feature 001 com uma linha extra por request no stderr.

E o mesmo app que `python -m servidor_mcp` monta (criar_servidor + streamable_http_app +
log_requests). Entre o log_requests e o app do SDK entra um wrapper ASGI que imprime, logo depois
da linha normal do log, os headers MCP-Protocol-Version, Mcp-Method e Mcp-Name e as chaves
reservadas do `_meta` (protocolVersion, clientInfo e clientCapabilities) de cada POST. Nunca
imprime o requestState. Serve so para os spikes e para o quickstart do agente: nao faz parte da
entrega e nao altera o servidor.

Uso (a partir da raiz do repo, com o venv do servidor):
    REQUEST_STATE_SECRET=<hex> MCP_PORT=7311 \
        servidor-mcp/.venv/Scripts/python.exe -I specs/002-agente-a2a/spike/servidor_espiao.py .
"""

import json
import os
import sys
from pathlib import Path

REPO = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(REPO / "servidor-mcp"))

import uvicorn  # noqa: E402
from servidor_mcp.log_requests import log_requests  # noqa: E402
from servidor_mcp.servidor import criar_servidor  # noqa: E402

CABECALHOS = ("mcp-protocol-version", "mcp-method", "mcp-name")
RESERVADAS = (
    "io.modelcontextprotocol/protocolVersion",
    "io.modelcontextprotocol/clientInfo",
    "io.modelcontextprotocol/clientCapabilities",
)


def _meta(corpo: bytes) -> str:
    try:
        meta = json.loads(corpo).get("params", {}).get("_meta", {})
    except (ValueError, AttributeError):
        return "corpo-invalido"
    return json.dumps({k.split("/")[1]: meta.get(k) for k in RESERVADAS}, ensure_ascii=False, separators=(",", ":"))


def espiar(app):
    async def envolvido(scope, receive, send):
        if scope["type"] != "http" or scope.get("method") != "POST":
            await app(scope, receive, send)
            return
        partes = []
        while True:
            mensagem = await receive()
            partes.append(mensagem.get("body", b""))
            if mensagem["type"] != "http.request" or not mensagem.get("more_body", False):
                break
        corpo = b"".join(partes)
        vistos = {k.decode(): v.decode() for k, v in scope["headers"]}
        headers = " ".join(f"{nome}={vistos.get(nome, '-')}" for nome in CABECALHOS)
        print(f"espiao {headers} meta={_meta(corpo)}", file=sys.stderr, flush=True)
        fila = [{"type": "http.request", "body": corpo, "more_body": False}]

        async def receive_reinjetado():
            return fila.pop(0) if fila else await receive()

        await app(scope, receive_reinjetado, send)

    return envolvido


def main() -> None:
    chave = bytes.fromhex(os.environ["REQUEST_STATE_SECRET"])
    porta = int(os.environ.get("MCP_PORT", "7311"))
    sdk = criar_servidor(chave).streamable_http_app(streamable_http_path="/mcp", json_response=True, stateless_http=True)
    app = log_requests(espiar(sdk))
    print(f"espiao ouvindo em http://127.0.0.1:{porta}/mcp", file=sys.stderr, flush=True)
    uvicorn.run(app, host="127.0.0.1", port=porta, log_level="warning", access_log=False)


if __name__ == "__main__":
    main()
