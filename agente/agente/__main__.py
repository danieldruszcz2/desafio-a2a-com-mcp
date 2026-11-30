"""Boot do agente: valida o ambiente, abre os sockets e serve o app com uvicorn.

O boot não fala com o servidor MCP: o agente sobe mesmo com ele desligado.
"""

import os
import re
import socket
import sys
from typing import NoReturn
from urllib.parse import urlsplit

import uvicorn

from .a2a import criar_app
from .mensagens import OUVINDO, PORTA_INVALIDA, PORTA_OCUPADA, SEM_IPV6, URL_MCP_INVALIDA

URL_MCP_PADRAO = "http://127.0.0.1:7301/mcp"
PORTA_PADRAO = "7300"
HOST_IPV4 = "127.0.0.1"
HOST_IPV6 = "::1"
# Como o asyncio: no Windows, SO_REUSEADDR deixaria outro processo escutar na mesma porta.
REUSAR_ENDERECO = os.name == "posix" and sys.platform != "cygwin"


def _falhar(mensagem: str) -> NoReturn:
    print(mensagem, file=sys.stderr, flush=True)
    sys.exit(1)


def _ler_url() -> str:
    url = os.environ.get("MCP_URL") or URL_MCP_PADRAO
    try:
        partes = urlsplit(url)
        host = partes.hostname
    except ValueError:
        _falhar(URL_MCP_INVALIDA)
    if partes.scheme not in ("http", "https") or not host:
        _falhar(URL_MCP_INVALIDA)
    return url


def _ler_porta() -> int:
    texto = os.environ.get("AGENTE_PORT") or PORTA_PADRAO
    if not re.fullmatch(r"[0-9]{1,5}", texto):
        _falhar(PORTA_INVALIDA)
    porta = int(texto)
    if not 1 <= porta <= 65535:
        _falhar(PORTA_INVALIDA)
    return porta


def _abrir(familia: socket.AddressFamily, host: str, porta: int) -> socket.socket:
    sock = socket.socket(familia, socket.SOCK_STREAM)
    try:
        if REUSAR_ENDERECO:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        if familia == socket.AF_INET6:
            sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
        sock.bind((host, porta))
    except BaseException:
        sock.close()
        raise
    return sock


def main() -> None:
    # Tudo é validado antes de criar qualquer socket, para que nenhuma falha de boot deixe porta
    # aberta.
    url = _ler_url()
    porta = _ler_porta()

    try:
        sockets = [_abrir(socket.AF_INET, HOST_IPV4, porta)]
    except OSError as erro:
        _falhar(PORTA_OCUPADA.format(porta, erro))

    # A escuta em ::1 é o que faz `localhost` responder sem a espera da tentativa por IPv6. Sem
    # IPv6 na máquina, a própria criação do socket falha com OSError.
    try:
        sockets.append(_abrir(socket.AF_INET6, HOST_IPV6, porta))
    except OSError as erro:
        print(SEM_IPV6.format(porta, erro), file=sys.stderr, flush=True)

    print(OUVINDO.format(porta, url), file=sys.stderr, flush=True)
    config = uvicorn.Config(criar_app(url), log_level="warning", access_log=False)
    uvicorn.Server(config).run(sockets=sockets)


if __name__ == "__main__":
    main()
