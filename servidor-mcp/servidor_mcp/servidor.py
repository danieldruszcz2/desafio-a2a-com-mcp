"""Servidor MCP da central de salas: tools, resource e criação do MCPServer."""

import dataclasses
import json
from collections.abc import Mapping
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Annotated, Any, Literal

from mcp.server.context import CallNext, HandlerResult, ServerRequestContext
from mcp.server.mcpserver import (
    AcceptedElicitation,
    CancelledElicitation,
    DeclinedElicitation,
    Elicit,
    ElicitationResult,
    MCPServer,
    RequestStateSecurity,
    Resolve,
)
from mcp.shared.exceptions import MCPError
from mcp.types import INVALID_PARAMS, CallToolResult, InputRequiredResult, TextContent
from pydantic import BaseModel, ConfigDict, Field, create_model

from .dominio import (
    DIR_DADOS,
    Estado,
    Reserva,
    alternativas,
    carregar,
    conflitos,
    instante,
    validar_pedido,
)
from .mensagens import (
    DESC_CONSULTAR,
    DESC_LISTAR,
    DESC_RESERVAR,
    DESCRICAO_ESCOLHA,
    ESTADO_INVALIDO,
    MENSAGEM_PERGUNTA,
    MOTIVO_RECUSADO,
    SALA_INDISPONIVEL,
    SEM_ALTERNATIVAS,
)

# Estado em memória do processo, carregado em criar_servidor. As tools, o resource e o resolver
# são funções de módulo e leem daqui.
_estado: Estado

# Contexto de um único tools/call, criado e descartado pelo middleware selar_ofertadas. Guarda,
# em "ofertadas", as alternativas mostradas ao cliente na pausa. O default é None, e nunca um
# dict, para que nenhum request enxergue o dict de outro.
_rodada: ContextVar[dict | None] = ContextVar("rodada", default=None)


class SalaOut(BaseModel):
    id: str
    nome: str
    capacidade: int
    recursos: list[str]


class ListaDeSalas(BaseModel):
    salas: list[SalaOut]


class ConflitoOut(BaseModel):
    id: str
    inicio: str
    fim: str
    responsavel: str


class Disponibilidade(BaseModel):
    sala: str
    livre: bool
    conflitos: list[ConflitoOut]


class ReservaOut(BaseModel):
    # A ordem dos campos é a ordem das chaves no JSON do bloco de texto.
    reserva: str | None = None
    reservado: bool = True
    sala: str | None = None
    inicio: str | None = None
    fim: str | None = None
    responsavel: str | None = None
    politica: str | None = None
    motivo: str | None = None


# Decisões do resolver de reserva. Ficam só entre o resolver e a tool, e nunca vão para o wire.
@dataclass(frozen=True)
class Livre:
    pass


@dataclass(frozen=True)
class Falha:
    mensagem: str


def _sem_titulo(schema: dict[str, Any]) -> None:
    schema.pop("title", None)


def _const_vira_enum(schema: dict[str, Any]) -> None:
    # Com uma alternativa só, o pydantic gera "const". A elicitation de form só define seleção
    # por "enum", então o campo continua sendo uma lista, de um item.
    if "const" in schema:
        schema["enum"] = [schema.pop("const")]


def schema_escolha(ofertadas: list[str]) -> type[BaseModel]:
    """Modelo da pergunta de conflito: um campo `sala` restrito às alternativas oferecidas.

    O SDK renderiza o requestedSchema a partir dele e valida a resposta do cliente contra ele.
    """
    return create_model(
        "EscolhaDeSala",
        __config__=ConfigDict(json_schema_extra=_sem_titulo),
        sala=(
            Literal[tuple(ofertadas)],
            Field(title="Sala", description=DESCRICAO_ESCOLHA, json_schema_extra=_const_vira_enum),
        ),
    )


def _abrir_estado(texto: str) -> tuple[str, list[str]]:
    try:
        dados = json.loads(texto)
    except ValueError:
        dados = None
    if (
        isinstance(dados, dict)
        and isinstance(dados.get("sdk"), str)
        and isinstance(dados.get("ofertadas"), list)
        and all(isinstance(sala, str) for sala in dados["ofertadas"])
    ):
        return dados["sdk"], dados["ofertadas"]
    raise MCPError(code=INVALID_PARAMS, message=ESTADO_INVALIDO)


def _pede_entrada(resultado: HandlerResult) -> bool:
    if isinstance(resultado, InputRequiredResult):
        return True
    return isinstance(resultado, Mapping) and resultado.get("resultType") == "input_required"


async def selar_ofertadas(ctx: ServerRequestContext[Any, Any], call_next: CallNext) -> HandlerResult:
    """Leva as alternativas oferecidas na pausa dentro do requestState, ao lado do estado do SDK.

    Roda dentro do boundary do SDK: na entrada o requestState já foi verificado e chega como
    texto puro, e na saída o texto devolvido aqui é o que o boundary sela. O estado do SDK é
    repassado intacto, e o servidor não guarda nada entre a pausa e o retry.
    """
    if ctx.method != "tools/call":
        return await call_next(ctx)

    rodada: dict = {}
    if ctx.params is not None and ctx.params.get("requestState") is not None:
        estado_sdk, ofertadas = _abrir_estado(ctx.params["requestState"])
        rodada["ofertadas"] = ofertadas
        ctx = dataclasses.replace(ctx, params={**ctx.params, "requestState": estado_sdk})

    token = _rodada.set(rodada)
    try:
        resultado = await call_next(ctx)
    finally:
        _rodada.reset(token)

    if not _pede_entrada(resultado) or "ofertadas" not in rodada:
        return resultado
    if isinstance(resultado, Mapping):
        estado_sdk = resultado.get("requestState")
    else:
        estado_sdk = resultado.request_state
    if not isinstance(estado_sdk, str):
        return resultado
    selado = json.dumps({"sdk": estado_sdk, "ofertadas": rodada["ofertadas"]}, separators=(",", ":"))
    if isinstance(resultado, Mapping):
        return {**resultado, "requestState": selado}
    return resultado.model_copy(update={"request_state": selado})


def _erro(mensagem: str) -> CallToolResult:
    # Um CallToolResult devolvido pela tool passa intacto pelo SDK: o cliente recebe só a
    # mensagem, sem o prefixo que o SDK acrescenta quando a tool levanta exceção.
    return CallToolResult(content=[TextContent(type="text", text=mensagem)], is_error=True)


def listar_salas() -> ListaDeSalas:
    return ListaDeSalas(
        salas=[
            SalaOut(id=s.id, nome=s.nome, capacidade=s.capacidade, recursos=list(s.recursos))
            for s in _estado.salas
        ]
    )


# A anotação de retorno fica só com o modelo de sucesso: é dela que o SDK gera o outputSchema,
# e ele não aceita CallToolResult numa união. O resultado de erro passa sem validação.
def consultar_disponibilidade(sala: str, inicio: str, fim: str) -> Disponibilidade:
    pedido = validar_pedido(_estado, sala, inicio, fim)
    if isinstance(pedido, str):
        return _erro(pedido)
    a, b = pedido
    encontrados = conflitos(_estado.reservas, sala, a, b)
    return Disponibilidade(
        sala=sala,
        livre=encontrados == [],
        conflitos=[
            ConflitoOut(id=r.id, inicio=r.inicio, fim=r.fim, responsavel=r.responsavel)
            for r in encontrados
        ],
    )


# O resolver fica no módulo, e não dentro de criar_servidor: o SDK usa "módulo:nome" dele como
# chave do inputRequests, e essa chave precisa ser a mesma em qualquer processo.
async def escolha_de_sala(sala: str, inicio: str, fim: str) -> Livre | Falha | Elicit[Any]:
    """Decide o pedido de reserva: segue livre, falha, ou pergunta qual alternativa usar.

    O SDK roda o resolver de novo no retry. Nessa rodada a pergunta é refeita com as
    alternativas que vieram seladas, sem olhar o conflito atual: assim ela é idêntica à da pausa
    e a resposta é validada contra o que o cliente viu. Se a sala escolhida foi ocupada nesse
    meio tempo, quem responde é a tool.
    """
    pedido = validar_pedido(_estado, sala, inicio, fim)
    if isinstance(pedido, str):
        return Falha(pedido)

    rodada = _rodada.get()
    if "ofertadas" in rodada:
        return Elicit(MENSAGEM_PERGUNTA, schema_escolha(rodada["ofertadas"]))

    a, b = pedido
    if not conflitos(_estado.reservas, sala, a, b):
        return Livre()
    candidatas = alternativas(_estado.salas, _estado.reservas, sala, a, b)
    if not candidatas:
        return Falha(SEM_ALTERNATIVAS)
    rodada["ofertadas"] = candidatas
    return Elicit(MENSAGEM_PERGUNTA, schema_escolha(candidatas))


def _concluida(reserva: Reserva) -> ReservaOut:
    return ReservaOut(
        reserva=reserva.id,
        reservado=True,
        sala=reserva.sala,
        inicio=reserva.inicio,
        fim=reserva.fim,
        responsavel=reserva.responsavel,
        politica=_estado.politica.versao,
        motivo=None,
    )


# O SDK preenche `decisao` com o resultado do resolver e o omite do inputSchema.
async def reservar_sala(
    sala: str,
    inicio: str,
    fim: str,
    responsavel: str,
    decisao: Annotated[ElicitationResult[Any], Resolve(escolha_de_sala)],
) -> ReservaOut:
    if isinstance(decisao, (DeclinedElicitation, CancelledElicitation)):
        return ReservaOut(reservado=False, motivo=MOTIVO_RECUSADO)

    escolha = decisao.data
    if isinstance(escolha, Falha):
        return _erro(escolha.mensagem)
    if isinstance(escolha, Livre):
        return _concluida(_estado.criar_reserva(sala, inicio, fim, responsavel))

    # Uma das alternativas oferecidas na pausa. Ela pode ter sido ocupada depois disso, e nesse
    # caso não há nova pergunta. A reserva vai para a sala escolhida, nunca para a pedida.
    if conflitos(_estado.reservas, escolha.sala, instante(inicio), instante(fim)):
        return _erro(SALA_INDISPONIVEL)
    return _concluida(_estado.criar_reserva(escolha.sala, inicio, fim, responsavel))


def politica_de_uso() -> str:
    return _estado.politica.texto


def criar_servidor(chave: bytes) -> MCPServer:
    global _estado
    _estado = carregar(DIR_DADOS)

    servidor = MCPServer(
        "central-de-salas",
        version="1.0.0",
        request_state_security=RequestStateSecurity(keys=[chave], ttl=600),
        # O SDK instala este middleware por dentro do boundary que sela e verifica o requestState.
        middleware=[selar_ofertadas],
        log_level="WARNING",
    )
    # A ordem de registro é a ordem do tools/list.
    servidor.add_tool(listar_salas, description=DESC_LISTAR)
    servidor.add_tool(consultar_disponibilidade, description=DESC_CONSULTAR)
    servidor.add_tool(reservar_sala, description=DESC_RESERVAR)
    servidor.resource("politica://uso", mime_type="text/markdown")(politica_de_uso)
    return servidor
