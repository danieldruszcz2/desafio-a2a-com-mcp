"""Host MCP do agente: uma sessão por turno da Task, sobre Streamable HTTP.

Cada turno abre o transporte e a sessão, faz os seus requests e fecha tudo. Nada sobrevive entre
turnos, exceto o contador de ids do processo, que mantém os ids de JSON-RPC únicos mesmo quando o
retry de uma pausa vai numa sessão nova.

Nenhum callback de elicitation é instalado: um `input_required` volta cru, como valor, e quem decide
o que fazer com ele é a ponte.
"""

import itertools
from collections.abc import AsyncIterator, Iterator, Mapping
from contextlib import asynccontextmanager
from typing import Any

import httpx2
from pydantic import TypeAdapter, ValidationError

from mcp import types
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.shared.exceptions import MCPError
from mcp.shared.jsonrpc_dispatcher import JSONRPCDispatcher

from .mensagens import ERRO_SERVIDOR, RESPOSTA_INESPERADA, SERVIDOR_INDISPONIVEL

FERRAMENTA = "reservar_sala"
POLITICA = "politica://uso"
PROTOCOLO = "2026-07-28"
TIMEOUT = 5.0
INFO = types.Implementation(name="agente-central-de-salas", version="1.0.0")
# Fixa a revisão do protocolo sem tráfego: nenhum server/discover é enviado, e o agente pode subir
# com o servidor MCP desligado.
DESCOBERTA = types.DiscoverResult(
    supported_versions=[PROTOCOLO],
    capabilities=types.ServerCapabilities(),
    result_type="complete",
    ttl_ms=0,
    cache_scope="public",
)
IDS = itertools.count(1)

_RESULTADO_DA_CHAMADA = TypeAdapter(types.CallToolResult | types.InputRequiredResult)
_SERVIDOR_FORA = frozenset({types.REQUEST_TIMEOUT, types.CONNECTION_CLOSED})


class SessaoAgente(ClientSession):
    """Sessão que anuncia só a elicitation por formulário.

    O SDK só anuncia elicitation quando recebe um callback, e então anuncia form e url. Um callback
    responderia à pausa sozinho, então a capability é declarada aqui, sem callback.
    """

    def _build_capabilities(self, version: str) -> types.ClientCapabilities:
        return types.ClientCapabilities(
            elicitation=types.ElicitationCapability(form=types.FormElicitationCapability())
        )


class DespachanteComIds(JSONRPCDispatcher):
    """Despachante que tira o id de cada request de um contador externo à sessão."""

    def __init__(self, leitura, escrita, ids: Iterator[int]) -> None:
        super().__init__(leitura, escrita)
        self._ids = ids

    async def send_raw_request(
        self,
        method: str,
        params: Mapping[str, Any] | None,
        opts=None,
        *,
        _related_request_id=None,
    ) -> dict[str, Any]:
        opts = {**(opts or {}), "request_id": next(self._ids)}
        return await super().send_raw_request(
            method, params, opts, _related_request_id=_related_request_id
        )


@asynccontextmanager
async def turno(url: str) -> AsyncIterator[SessaoAgente]:
    """Abre transporte e sessão para um turno da Task e fecha os dois no fim do bloco.

    Uma queda do transporte aparece na saída do bloco, como grupo de exceções.
    """
    async with streamable_http_client(url) as (leitura, escrita):
        despachante = DespachanteComIds(leitura, escrita, IDS)
        async with SessaoAgente(
            dispatcher=despachante, client_info=INFO, read_timeout_seconds=TIMEOUT
        ) as sessao:
            sessao.adopt(DESCOBERTA)
            yield sessao


async def listar(sessao: ClientSession, tp: str) -> types.ListToolsResult:
    return await sessao.list_tools(params=types.PaginatedRequestParams(_meta={"traceparent": tp}))


async def ler_politica(
    sessao: ClientSession, tp: str
) -> types.ReadResourceResult | types.InputRequiredResult:
    return await sessao.read_resource(
        POLITICA, meta={"traceparent": tp}, allow_input_required=True
    )


async def chamar(
    sessao: ClientSession,
    argumentos: dict[str, str],
    tp: str,
    input_responses: types.InputResponses | None = None,
    request_state: str | None = None,
) -> types.CallToolResult | types.InputRequiredResult:
    """O tools/call de reservar_sala. Um input_required volta como valor, sem resposta automática.

    Vai por send_request porque o call_tool da sessão dispara, numa sessão que não listou a tool,
    um tools/list extra e sem traceparent.
    """
    pedido = types.CallToolRequest(
        params=types.CallToolRequestParams(
            name=FERRAMENTA,
            arguments=argumentos,
            input_responses=input_responses,
            request_state=request_state,
            _meta={"traceparent": tp},
        )
    )
    return await sessao.send_request(pedido, _RESULTADO_DA_CHAMADA)


def _folhas(exc: BaseException) -> Iterator[BaseException]:
    filhas = getattr(exc, "exceptions", None)
    if isinstance(filhas, tuple):
        for filha in filhas:
            yield from _folhas(filha)
    else:
        yield exc


def _mensagem(exc: BaseException) -> str | None:
    if isinstance(exc, httpx2.TransportError):
        return SERVIDOR_INDISPONIVEL
    if isinstance(exc, MCPError):
        if exc.code in _SERVIDOR_FORA:
            return SERVIDOR_INDISPONIVEL
        if exc.code == types.PARSE_ERROR:
            return RESPOSTA_INESPERADA
        return ERRO_SERVIDOR.format(exc.code)
    if isinstance(exc, ValidationError):
        return RESPOSTA_INESPERADA
    return None


def classificar(exc: BaseException) -> str | None:
    """A mensagem da Task para um sinal de falha do SDK, ou None quando não é um sinal conhecido.

    Num grupo de exceções, a queda do transporte decide. Sem ela, decide a primeira folha conhecida.
    A mensagem e o data de um erro do servidor nunca entram no texto.
    """
    folhas = list(_folhas(exc))
    if any(isinstance(folha, httpx2.TransportError) for folha in folhas):
        return SERVIDOR_INDISPONIVEL
    for folha in folhas:
        mensagem = _mensagem(folha)
        if mensagem is not None:
            return mensagem
    return None
