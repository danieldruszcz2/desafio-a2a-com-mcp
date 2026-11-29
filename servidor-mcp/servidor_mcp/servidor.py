"""Servidor MCP da central de salas: tools, resource e criação do MCPServer."""

from dataclasses import dataclass
from typing import Annotated, Any

from mcp.server.mcpserver import (
    AcceptedElicitation,
    ElicitationResult,
    MCPServer,
    RequestStateSecurity,
    Resolve,
)
from mcp.types import CallToolResult, TextContent
from pydantic import BaseModel

from .dominio import DIR_DADOS, Estado, Reserva, carregar, conflitos, validar_pedido
from .mensagens import DESC_CONSULTAR, DESC_LISTAR, DESC_RESERVAR, SEM_ALTERNATIVAS

# Estado em memória do processo, carregado em criar_servidor. As tools, o resource e o resolver
# são funções de módulo e leem daqui.
_estado: Estado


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
async def escolha_de_sala(sala: str, inicio: str, fim: str) -> Livre | Falha:
    pedido = validar_pedido(_estado, sala, inicio, fim)
    if isinstance(pedido, str):
        return Falha(pedido)
    a, b = pedido
    if not conflitos(_estado.reservas, sala, a, b):
        return Livre()
    # Um intervalo ocupado nunca é reservado por cima: sem pergunta ao cliente, o pedido falha.
    return Falha(SEM_ALTERNATIVAS)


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
    # Enquanto o resolver não pergunta, a decisão chega sempre aceita, com Livre ou Falha.
    if isinstance(decisao, AcceptedElicitation):
        if isinstance(decisao.data, Falha):
            return _erro(decisao.data.mensagem)
        if isinstance(decisao.data, Livre):
            return _concluida(_estado.criar_reserva(sala, inicio, fim, responsavel))


def politica_de_uso() -> str:
    return _estado.politica.texto


def criar_servidor(chave: bytes) -> MCPServer:
    global _estado
    _estado = carregar(DIR_DADOS)

    servidor = MCPServer(
        "central-de-salas",
        version="1.0.0",
        request_state_security=RequestStateSecurity(keys=[chave], ttl=600),
        log_level="WARNING",
    )
    # A ordem de registro é a ordem do tools/list.
    servidor.add_tool(listar_salas, description=DESC_LISTAR)
    servidor.add_tool(consultar_disponibilidade, description=DESC_CONSULTAR)
    servidor.add_tool(reservar_sala, description=DESC_RESERVAR)
    servidor.resource("politica://uso", mime_type="text/markdown")(politica_de_uso)
    return servidor
