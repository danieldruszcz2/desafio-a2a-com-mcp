"""A ponte entre a Task A2A e o servidor MCP.

Cada turno da Task abre uma sessão MCP própria, faz os seus requests e fecha a sessão. O que volta
do servidor vira um desfecho, e o desfecho decide o estado da Task: pausada à espera da escolha,
concluída, cancelada ou falha. Toda falha termina a Task em TASK_STATE_FAILED, e nenhuma Task fica
presa em TASK_STATE_WORKING.

Um input_required nunca é respondido aqui. Ele vira TASK_STATE_INPUT_REQUIRED, a sessão fecha, e a
pendência vive só na Task até o cliente A2A responder. O retry vai num turno novo, com a chave e o
requestState guardados, sem alteração.
"""

import json
import re
import sys
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from mcp.types import (
    CallToolResult,
    ElicitRequest,
    ElicitRequestFormParams,
    ElicitResult,
    InputRequiredResult,
    ListToolsResult,
    ReadResourceResult,
    TextContent,
)

from . import cliente_mcp
from .cliente_mcp import SessaoAgente
from .mensagens import (
    ALTERNATIVAS,
    FALHA_INTERNA,
    FERRAMENTA_INDISPONIVEL,
    RESERVA_CONFIRMADA,
    RESERVA_RECUSADA,
    RESPOSTA_INESPERADA,
)
from .pedido import Escolha, Pedido, Recusa, ler_resposta, texto_unico
from .tarefas import Pendencia, Tarefa
from .trace import Trace, traceparent

CAMPOS_DO_PEDIDO = frozenset({"sala", "inicio", "fim", "responsavel"})
CAMPOS_DA_RESERVA = ("reserva", "sala", "inicio", "fim", "responsavel")
METODO_ELICITATION = "elicitation/create"
MODO_FORM = "form"
CAMPO_SALA = "sala"
_VERSAO = re.compile(r"versao: (\S+)")


@dataclass(frozen=True)
class Pausada:
    pendencia: Pendencia


@dataclass(frozen=True)
class Concluida:
    reserva: dict[str, str]


@dataclass(frozen=True)
class Recusada:
    pass


@dataclass(frozen=True)
class Falhou:
    texto: str


Desfecho = Pausada | Concluida | Recusada | Falhou


async def abrir(url: str, tarefa: Tarefa, pedido: Pedido, span: str | None) -> None:
    """O turno de abertura: descoberta, política e chamada, numa sessão só.

    Cada request leva um traceparent novo, com o trace da Task e um span que nunca é o recebido.
    """
    argumentos = pedido.argumentos()

    async def passos(sessao: SessaoAgente) -> Desfecho:
        lista = await cliente_mcp.listar(sessao, traceparent(tarefa.trace, span))
        if not _ferramenta_disponivel(lista):
            return Falhou(FERRAMENTA_INDISPONIVEL)
        politica = await cliente_mcp.ler_politica(sessao, traceparent(tarefa.trace, span))
        versao = _versao_da_politica(politica)
        if versao is None:
            return Falhou(RESPOSTA_INESPERADA)
        tarefa.versao_politica = versao
        resultado = await cliente_mcp.chamar(sessao, argumentos, traceparent(tarefa.trace, span))
        return _traduzir(resultado, argumentos)

    _aplicar(tarefa, await _turno(url, tarefa, passos))


def pausar(tarefa: Tarefa, pendencia: Pendencia) -> None:
    """Onde o input_required vira TASK_STATE_INPUT_REQUIRED.

    A linha de alternativas reproduz o que o servidor mandou, na mesma ordem. A mensagem da
    elicitation, a chave e o requestState ficam de fora: só a pendência os guarda.
    """
    tarefa.pausar(pendencia, ALTERNATIVAS.format(", ".join(pendencia.alternativas)))


def receber_resposta(
    tarefa: Tarefa, mensagem: dict, trace: Trace | None
) -> Escolha | Recusa | None:
    """Confere a resposta à pausa contra a pendência e já muda a Task, sem await.

    Uma resposta fora do formato, ou uma escolha que não está entre as alternativas (comparação
    exata), repete a pausa sem request MCP e devolve None. Uma resposta válida passa a Task a
    TASK_STATE_WORKING e é devolvida para o retry. Por ser síncrona, duas continuações da mesma Task
    nunca passam as duas por aqui.
    """
    texto = texto_unico(mensagem)
    resposta = ler_resposta(texto) if texto is not None else None
    if isinstance(resposta, Escolha) and resposta.sala not in tarefa.pendencia.alternativas:
        resposta = None
    if resposta is None:
        tarefa.repetir_pausa(mensagem)
        return None
    tarefa.retomar(mensagem, trace)
    return resposta


async def retomar(url: str, tarefa: Tarefa, resposta: Escolha | Recusa, span: str | None) -> None:
    """O retry: o mesmo tools/call, num turno novo, com a resposta e o requestState da pendência.

    Não há tools/list nem resources/read. O id sai do contador do processo e por isso é novo. Um
    novo input_required pausa a Task de novo, com a pendência nova.
    """
    pendencia = tarefa.pendencia
    recusa = isinstance(resposta, Recusa)
    if recusa:
        entrada = ElicitResult(action="decline")
    else:
        entrada = ElicitResult(action="accept", content={CAMPO_SALA: resposta.sala})

    async def passos(sessao: SessaoAgente) -> Desfecho:
        resultado = await cliente_mcp.chamar(
            sessao,
            pendencia.argumentos,
            traceparent(tarefa.trace, span),
            input_responses={pendencia.chave: entrada},
            request_state=pendencia.request_state,
        )
        return _traduzir(resultado, pendencia.argumentos, recusa)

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


def _traduzir(
    resultado: CallToolResult | InputRequiredResult,
    argumentos: dict[str, str],
    recusa: bool = False,
) -> Desfecho:
    """O desfecho do tools/call. `recusa` diz se o turno é o retry de um decline."""
    if isinstance(resultado, InputRequiredResult):
        pendencia = _pendencia(resultado, argumentos)
        return Falhou(RESPOSTA_INESPERADA) if pendencia is None else Pausada(pendencia)
    if resultado.is_error:
        textos = [bloco.text for bloco in resultado.content if isinstance(bloco, TextContent)]
        # O texto da tool passa sem alteração.
        return Falhou(textos[0]) if len(textos) == 1 else Falhou(RESPOSTA_INESPERADA)
    if recusa:
        # Depois de um decline, só a recusa confirmada vale. Qualquer outro resultado sem erro,
        # inclusive uma reserva, está fora do contrato.
        conteudo = resultado.structured_content
        if isinstance(conteudo, dict) and conteudo.get("reservado") is False:
            return Recusada()
        return Falhou(RESPOSTA_INESPERADA)
    reserva = _reserva(resultado.structured_content)
    if reserva is None:
        return Falhou(RESPOSTA_INESPERADA)
    return Concluida(reserva)


def _pendencia(resultado: InputRequiredResult, argumentos: dict[str, str]) -> Pendencia | None:
    """A pendência, só para a forma do contrato: uma elicitation por formulário que restringe sala.

    O modo URL, mais de uma entrada ou um schema sem enum nem const ficam fora do contrato.
    """
    pedidos = resultado.input_requests or {}
    if len(pedidos) != 1:
        return None
    ((chave, pergunta),) = pedidos.items()
    if not isinstance(pergunta, ElicitRequest) or pergunta.method != METODO_ELICITATION:
        return None
    params = pergunta.params
    if not isinstance(params, ElicitRequestFormParams) or params.mode != MODO_FORM:
        return None
    alternativas = _alternativas(params.requested_schema)
    if alternativas is None:
        return None
    return Pendencia(resultado.request_state, chave, alternativas, dict(argumentos))


def _alternativas(esquema: dict) -> tuple[str, ...] | None:
    """O enum de sala na ordem recebida, ou o const quando há uma só alternativa."""
    propriedades = esquema.get("properties")
    sala = propriedades.get(CAMPO_SALA) if isinstance(propriedades, dict) else None
    if not isinstance(sala, dict):
        return None
    enum = sala.get("enum")
    if isinstance(enum, list) and enum and all(isinstance(valor, str) for valor in enum):
        return tuple(enum)
    const = sala.get("const")
    if isinstance(const, str):
        return (const,)
    return None


def _reserva(conteudo: object) -> dict[str, str] | None:
    if not isinstance(conteudo, dict) or conteudo.get("reservado") is not True:
        return None
    reserva = {campo: conteudo.get(campo) for campo in CAMPOS_DA_RESERVA}
    if not all(isinstance(valor, str) for valor in reserva.values()):
        return None
    return reserva


def _aplicar(tarefa: Tarefa, desfecho: Desfecho) -> None:
    if isinstance(desfecho, Pausada):
        pausar(tarefa, desfecho.pendencia)
    elif isinstance(desfecho, Concluida):
        reserva = desfecho.reserva
        conteudo = {campo: reserva[campo] for campo in CAMPOS_DA_RESERVA}
        # A versão é a lida do resource na abertura, mesmo que a tool devolva outra.
        conteudo["politica"] = tarefa.versao_politica
        tarefa.concluir(
            RESERVA_CONFIRMADA.format(reserva=reserva["reserva"], sala=reserva["sala"]),
            json.dumps(conteudo, ensure_ascii=False),
        )
    elif isinstance(desfecho, Recusada):
        tarefa.cancelar(RESERVA_RECUSADA)
    else:
        tarefa.falhar(desfecho.texto)
