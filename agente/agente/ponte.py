"""A ponte entre a Task A2A e o servidor MCP.

Cada turno da Task abre uma sessão MCP própria, faz os seus requests e fecha a sessão. O que volta
do servidor vira um desfecho, e o desfecho decide o estado da Task. Toda falha termina a Task em
TASK_STATE_FAILED: nenhuma Task fica presa em TASK_STATE_WORKING.
"""

import json
import re
import sys
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from mcp.types import (
    CallToolResult,
    InputRequiredResult,
    ListToolsResult,
    ReadResourceResult,
    TextContent,
)

from . import cliente_mcp
from .cliente_mcp import SessaoAgente
from .mensagens import (
    FALHA_INTERNA,
    FERRAMENTA_INDISPONIVEL,
    RESERVA_CONFIRMADA,
    RESPOSTA_INESPERADA,
)
from .pedido import Pedido
from .tarefas import Tarefa
from .trace import traceparent

CAMPOS_DO_PEDIDO = frozenset({"sala", "inicio", "fim", "responsavel"})
CAMPOS_DA_RESERVA = ("reserva", "sala", "inicio", "fim", "responsavel")
_VERSAO = re.compile(r"versao: (\S+)")


@dataclass(frozen=True)
class Concluida:
    reserva: dict[str, str]


@dataclass(frozen=True)
class Falhou:
    texto: str


Desfecho = Concluida | Falhou


async def abrir(url: str, tarefa: Tarefa, pedido: Pedido, span: str | None) -> None:
    """O turno de abertura: descoberta, política e chamada, numa sessão só.

    Cada request leva um traceparent novo, com o trace da Task e um span que nunca é o recebido.
    """

    async def passos(sessao: SessaoAgente) -> Desfecho:
        lista = await cliente_mcp.listar(sessao, traceparent(tarefa.trace, span))
        if not _ferramenta_disponivel(lista):
            return Falhou(FERRAMENTA_INDISPONIVEL)
        politica = await cliente_mcp.ler_politica(sessao, traceparent(tarefa.trace, span))
        versao = _versao_da_politica(politica)
        if versao is None:
            return Falhou(RESPOSTA_INESPERADA)
        tarefa.versao_politica = versao
        resultado = await cliente_mcp.chamar(
            sessao, pedido.argumentos(), traceparent(tarefa.trace, span)
        )
        return _traduzir(resultado)

    _aplicar(tarefa, await _turno(url, tarefa, passos))


async def _turno(
    url: str, tarefa: Tarefa, passos: Callable[[SessaoAgente], Awaitable[Desfecho]]
) -> Desfecho:
    """Roda os passos de um turno e devolve o desfecho, mesmo quando o servidor falha.

    O desfecho é decidido dentro do bloco da sessão. Só a queda do transporte atravessa o fim do
    bloco, e ela decide apenas quando nada foi decidido antes.
    """
    desfecho: Desfecho | None = None
    try:
        async with cliente_mcp.turno(url) as sessao:
            try:
                desfecho = await passos(sessao)
            except Exception as exc:
                desfecho = _falha(tarefa, exc)
    except Exception as exc:
        if desfecho is None:
            desfecho = _falha(tarefa, exc)
    if desfecho is None:
        desfecho = Falhou(RESPOSTA_INESPERADA)
    return desfecho


def _falha(tarefa: Tarefa, exc: BaseException) -> Falhou:
    texto = cliente_mcp.classificar(exc)
    if texto is None:
        # Só o nome do tipo: a mensagem da exceção pode trazer argumentos ou o requestState.
        print(FALHA_INTERNA.format(tarefa.id, type(exc).__name__), file=sys.stderr, flush=True)
        return Falhou(RESPOSTA_INESPERADA)
    return Falhou(texto)


def _ferramenta_disponivel(lista: ListToolsResult) -> bool:
    """reservar_sala está na primeira página e só exige campos que o pedido tem."""
    for ferramenta in lista.tools:
        if ferramenta.name == cliente_mcp.FERRAMENTA:
            obrigatorios = ferramenta.input_schema.get("required", [])
            return isinstance(obrigatorios, list) and all(
                isinstance(campo, str) and campo in CAMPOS_DO_PEDIDO for campo in obrigatorios
            )
    return False


def _versao_da_politica(politica: ReadResourceResult | InputRequiredResult) -> str | None:
    if not isinstance(politica, ReadResourceResult) or not politica.contents:
        return None
    texto = getattr(politica.contents[0], "text", None)
    if not isinstance(texto, str):
        return None
    linhas = texto.splitlines()
    casou = _VERSAO.fullmatch(linhas[0]) if linhas else None
    return casou.group(1) if casou else None


def _traduzir(resultado: CallToolResult | InputRequiredResult) -> Desfecho:
    if isinstance(resultado, InputRequiredResult):
        # Ramo provisório: enquanto a pausa não existe, um input_required não é respondido nem
        # reserva nada, e a Task termina como resposta inesperada.
        return Falhou(RESPOSTA_INESPERADA)
    if resultado.is_error:
        textos = [bloco.text for bloco in resultado.content if isinstance(bloco, TextContent)]
        # O texto da tool passa sem alteração.
        return Falhou(textos[0]) if len(textos) == 1 else Falhou(RESPOSTA_INESPERADA)
    reserva = _reserva(resultado.structured_content)
    if reserva is None:
        return Falhou(RESPOSTA_INESPERADA)
    return Concluida(reserva)


def _reserva(conteudo: object) -> dict[str, str] | None:
    if not isinstance(conteudo, dict) or conteudo.get("reservado") is not True:
        return None
    reserva = {campo: conteudo.get(campo) for campo in CAMPOS_DA_RESERVA}
    if not all(isinstance(valor, str) for valor in reserva.values()):
        return None
    return reserva


def _aplicar(tarefa: Tarefa, desfecho: Desfecho) -> None:
    if isinstance(desfecho, Concluida):
        reserva = desfecho.reserva
        conteudo = {campo: reserva[campo] for campo in CAMPOS_DA_RESERVA}
        # A versão é a lida do resource na abertura, mesmo que a tool devolva outra.
        conteudo["politica"] = tarefa.versao_politica
        tarefa.concluir(
            RESERVA_CONFIRMADA.format(reserva=reserva["reserva"], sala=reserva["sala"]),
            json.dumps(conteudo, ensure_ascii=False),
        )
    else:
        tarefa.falhar(desfecho.texto)
