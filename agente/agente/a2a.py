"""Lado A2A do agente: o Agent Card e o endpoint JSON-RPC 2.0 de /a2a.

Os handlers são async def e rodam no laço do asyncio. Entre a leitura do corpo e a mudança de estado
de uma Task não há await, e por isso dois requests nunca se intercalam nesse trecho.

Toda resposta JSON-RPC, de sucesso ou de erro, sai com HTTP 200. Os métodos HTTP errados recebem 405
e os caminhos desconhecidos 404, ambos do Starlette.
"""

import json
import re

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from . import ponte, tarefas
from .mensagens import (
    CONTEXTO_DIVERGENTE,
    ID_INVALIDO,
    JSON_INVALIDO,
    MENSAGEM_INVALIDA,
    METODO_DESCONHECIDO,
    PEDIDO_INVALIDO,
    REQUEST_INVALIDO,
    TASK_EM_PROCESSAMENTO,
    TASK_NAO_ENCONTRADA,
    TASK_TERMINAL,
    VERSAO_NAO_SUPORTADA,
)
from .pedido import ler_pedido, texto_unico
from .trace import ler_traceparent, novo_trace, span_recebido

# O card é fixo: nada de Task, de pausa ou do servidor MCP entra nele, e a URL anunciada não muda
# com a porta de escuta.
CARD = {
    "name": "Central de Salas",
    "description": "Reserva salas de reuniao da Hill Valley Tech.",
    "provider": {
        "organization": "Hill Valley Tech",
        "url": "https://hillvalley.example",
    },
    "version": "1.0.0",
    "supportedInterfaces": [
        {
            "url": "http://127.0.0.1:7300/a2a",
            "protocolBinding": "JSONRPC",
            "protocolVersion": "1.0",
        }
    ],
    "capabilities": {
        "streaming": False,
        "pushNotifications": False,
        "extendedAgentCard": False,
    },
    "defaultInputModes": ["text/plain"],
    "defaultOutputModes": ["text/plain"],
    "skills": [
        {
            "id": "reservar-sala",
            "name": "Reservar sala",
            "description": (
                "Reserva uma sala em um intervalo."
                " Se houver conflito, pergunta qual alternativa usar."
            ),
            "tags": ["salas", "agenda"],
            "inputModes": ["text/plain"],
            "outputModes": ["text/plain"],
            "examples": [
                "reservar sala=sala-garagem inicio=2026-11-03T14:00:00-03:00"
                " fim=2026-11-03T15:00:00-03:00 responsavel=Marty"
            ],
        }
    ],
}

# --- protocolo -----------------------------------------------------------------------------

CODIGO_PARSE = -32700
CODIGO_REQUEST = -32600
CODIGO_METODO = -32601
CODIGO_PARAMS = -32602
CODIGO_TASK_NOT_FOUND = -32001
CODIGO_UNSUPPORTED_OPERATION = -32004
CODIGO_VERSION_NOT_SUPPORTED = -32009

REASON_TASK_NOT_FOUND = "TASK_NOT_FOUND"
REASON_UNSUPPORTED_OPERATION = "UNSUPPORTED_OPERATION"
REASON_VERSION_NOT_SUPPORTED = "VERSION_NOT_SUPPORTED"
TIPO_ERROR_INFO = "type.googleapis.com/google.rpc.ErrorInfo"
DOMINIO_A2A = "a2a-protocol.org"

SEND_MESSAGE = "SendMessage"
GET_TASK = "GetTask"
PAPEL_USUARIO = "ROLE_USER"
_IDS_OPCIONAIS = ("taskId", "contextId")
# Major.Minor igual a 1.0, com ou sem patch.
_VERSAO_ACEITA = re.compile(r"1\.0(\.[0-9]+)?")


def _erro(id_request: str | int | None, code: int, message: str, reason: str | None = None) -> dict:
    erro: dict = {"code": code, "message": message}
    if reason is not None:
        erro["data"] = [{"@type": TIPO_ERROR_INFO, "reason": reason, "domain": DOMINIO_A2A}]
    return {"jsonrpc": "2.0", "id": id_request, "error": erro}


def _sucesso(id_request: str | int, tarefa: tarefas.Tarefa) -> dict:
    return {"jsonrpc": "2.0", "id": id_request, "result": {"task": tarefas.para_wire(tarefa)}}


def _id_do_request(corpo: object) -> str | int | None:
    """O id, quando o corpo é um objeto e o id é uma string ou um inteiro (bool não conta)."""
    if not isinstance(corpo, dict):
        return None
    id_request = corpo.get("id")
    if isinstance(id_request, bool) or not isinstance(id_request, (str, int)):
        return None
    return id_request


def _versao_aceita(valor: str | None) -> bool:
    """Ausente ou vazio vale 1.0, porque o validador não envia o header."""
    if valor is None or not valor.strip():
        return True
    return _VERSAO_ACEITA.fullmatch(valor.strip()) is not None


def _mensagem_valida(mensagem: object) -> bool:
    if not isinstance(mensagem, dict):
        return False
    id_mensagem = mensagem.get("messageId")
    partes = mensagem.get("parts")
    return (
        isinstance(id_mensagem, str)
        and id_mensagem != ""
        and mensagem.get("role") == PAPEL_USUARIO
        and isinstance(partes, list)
        and all(isinstance(parte, dict) for parte in partes)
        and all(isinstance(mensagem[campo], str) for campo in _IDS_OPCIONAIS if campo in mensagem)
    )


# --- handlers ------------------------------------------------------------------------------

async def card(request: Request) -> JSONResponse:
    return JSONResponse(CARD)


def criar_app(url: str) -> Starlette:
    """Monta o app do agente. `url` é o endpoint do servidor MCP que a ponte usa."""

    async def rpc(request: Request) -> JSONResponse:
        return JSONResponse(await _atender(request, url))

    return Starlette(
        routes=[
            Route("/.well-known/agent-card.json", card, methods=["GET"]),
            Route("/a2a", rpc, methods=["POST"]),
        ]
    )


async def _atender(request: Request, url: str) -> dict:
    """Confere o request na ordem do contrato de erros e despacha. Para no primeiro erro."""
    try:
        corpo = json.loads(await request.body())
    except ValueError:
        return _erro(None, CODIGO_PARSE, JSON_INVALIDO)

    id_request = _id_do_request(corpo)
    if (
        id_request is None
        or corpo.get("jsonrpc") != "2.0"
        or not isinstance(corpo.get("method"), str)
    ):
        return _erro(id_request, CODIGO_REQUEST, REQUEST_INVALIDO)

    if not _versao_aceita(request.headers.get("a2a-version")):
        return _erro(
            id_request,
            CODIGO_VERSION_NOT_SUPPORTED,
            VERSAO_NAO_SUPORTADA,
            REASON_VERSION_NOT_SUPPORTED,
        )

    metodo = corpo["method"]
    if metodo not in (SEND_MESSAGE, GET_TASK):
        return _erro(id_request, CODIGO_METODO, METODO_DESCONHECIDO)

    params = corpo.get("params")
    if metodo == GET_TASK:
        if not isinstance(params, dict):
            return _erro(id_request, CODIGO_PARAMS, ID_INVALIDO)
        return _consultar(id_request, params)
    if not isinstance(params, dict):
        return _erro(id_request, CODIGO_PARAMS, MENSAGEM_INVALIDA)
    return await _enviar(id_request, params, request.headers.getlist("traceparent"), url)


async def _enviar(id_request: str | int, params: dict, valores: list[str], url: str) -> dict:
    mensagem = params.get("message")
    if not _mensagem_valida(mensagem):
        return _erro(id_request, CODIGO_PARAMS, MENSAGEM_INVALIDA)
    if "taskId" in mensagem:
        return await _continuar(id_request, mensagem, valores, url)

    # Do header à Task em TASK_STATE_WORKING, sem await. O contextId de uma mensagem nova, a
    # configuration e o metadata são ignorados.
    trace = ler_traceparent(valores) or novo_trace()
    tarefa = tarefas.criar(mensagem, trace)
    tarefa.trabalhar()

    texto = texto_unico(mensagem)
    lido = ler_pedido(texto) if texto is not None else None
    if lido is None:
        tarefa.falhar(PEDIDO_INVALIDO)
    else:
        tarefa.pedido = lido
        await ponte.abrir(url, tarefa, lido, span_recebido(valores))
    return _sucesso(id_request, tarefa)


async def _continuar(id_request: str | int, mensagem: dict, valores: list[str], url: str) -> dict:
    """Uma mensagem com taskId.

    Da leitura do corpo até a resposta à pausa mudar a Task não há await. Por isso uma segunda
    continuação que chega durante o retry encontra TASK_STATE_WORKING e não dispara outro retry.
    """
    tarefa = tarefas.obter(mensagem["taskId"])
    if tarefa is None:
        return _erro(id_request, CODIGO_TASK_NOT_FOUND, TASK_NAO_ENCONTRADA, REASON_TASK_NOT_FOUND)
    if "contextId" in mensagem and mensagem["contextId"] != tarefa.context_id:
        return _erro(id_request, CODIGO_PARAMS, CONTEXTO_DIVERGENTE)
    if tarefa.estado in tarefas.TERMINAIS:
        return _erro(
            id_request, CODIGO_UNSUPPORTED_OPERATION, TASK_TERMINAL, REASON_UNSUPPORTED_OPERATION
        )
    if tarefa.estado in (tarefas.SUBMITTED, tarefas.WORKING):
        return _erro(
            id_request,
            CODIGO_UNSUPPORTED_OPERATION,
            TASK_EM_PROCESSAMENTO,
            REASON_UNSUPPORTED_OPERATION,
        )
    # TASK_STATE_INPUT_REQUIRED: a resposta repete a pausa ou dispara o retry. Um header traceparent
    # válido troca o trace da Task, e um ausente ou inválido mantém o guardado.
    resposta = ponte.receber_resposta(tarefa, mensagem, ler_traceparent(valores))
    if resposta is not None:
        await ponte.retomar(url, tarefa, resposta, span_recebido(valores))
    return _sucesso(id_request, tarefa)


def _consultar(id_request: str | int, params: dict) -> dict:
    """GetTask: o estado corrente, na hora e em qualquer estado. historyLength é ignorado."""
    id_tarefa = params.get("id")
    if not isinstance(id_tarefa, str):
        return _erro(id_request, CODIGO_PARAMS, ID_INVALIDO)
    tarefa = tarefas.obter(id_tarefa)
    if tarefa is None:
        return _erro(id_request, CODIGO_TASK_NOT_FOUND, TASK_NAO_ENCONTRADA, REASON_TASK_NOT_FOUND)
    return _sucesso(id_request, tarefa)
