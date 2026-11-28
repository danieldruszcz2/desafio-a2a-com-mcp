"""Boot do servidor: valida o ambiente, monta o app e o serve com uvicorn."""

import os
import sys
from typing import NoReturn

import uvicorn

from .log_requests import log_requests
from .mensagens import PORTA_INVALIDA, SEGREDO_AUSENTE, SEGREDO_CURTO, SEGREDO_NAO_HEX
from .servidor import criar_servidor

HOST = "127.0.0.1"
PORTA_PADRAO = 7301
CAMINHO_PADRAO = "/mcp"
MINIMO_BYTES_CHAVE = 32


def _falhar(mensagem: str) -> NoReturn:
    print(mensagem, file=sys.stderr, flush=True)
    sys.exit(1)


def _ler_chave() -> bytes:
    valor = os.environ.get("REQUEST_STATE_SECRET", "")
    if not valor:
        _falhar(SEGREDO_AUSENTE)
    try:
        chave = bytes.fromhex(valor)
    except ValueError:
        _falhar(SEGREDO_NAO_HEX)
    if len(chave) < MINIMO_BYTES_CHAVE:
        _falhar(SEGREDO_CURTO.format(len(chave)))
    return chave


def _ler_porta() -> int:
    texto = os.environ.get("MCP_PORT") or str(PORTA_PADRAO)
    try:
        porta = int(texto)
    except ValueError:
        _falhar(PORTA_INVALIDA)
    if not 1 <= porta <= 65535:
        _falhar(PORTA_INVALIDA)
    return porta


def main() -> None:
    # Tudo é validado antes de montar o app, para que nada escute numa porta com
    # configuração inválida.
    chave = _ler_chave()
    porta = _ler_porta()
    caminho = os.environ.get("MCP_PATH") or CAMINHO_PADRAO

    servidor = criar_servidor(chave)
    app = log_requests(
        servidor.streamable_http_app(
            streamable_http_path=caminho,
            json_response=True,
            stateless_http=True,
        )
    )

    print(f"central-de-salas ouvindo em http://{HOST}:{porta}{caminho}", file=sys.stderr, flush=True)
    uvicorn.run(app, host=HOST, port=porta, log_level="warning", access_log=False)


if __name__ == "__main__":
    main()
