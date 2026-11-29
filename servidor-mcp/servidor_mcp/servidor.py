"""Servidor MCP da central de salas: tools, resource e criação do MCPServer."""

from mcp.server.mcpserver import MCPServer, RequestStateSecurity
from mcp.types import CallToolResult, TextContent
from pydantic import BaseModel

from .dominio import DIR_DADOS, Estado, carregar, conflitos, validar_pedido
from .mensagens import DESC_CONSULTAR, DESC_LISTAR

# Estado em memória do processo, carregado em criar_servidor. As tools e o resource são
# funções de módulo e leem daqui.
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
    servidor.add_tool(listar_salas, description=DESC_LISTAR)
    servidor.add_tool(consultar_disponibilidade, description=DESC_CONSULTAR)
    servidor.resource("politica://uso", mime_type="text/markdown")(politica_de_uso)
    return servidor
