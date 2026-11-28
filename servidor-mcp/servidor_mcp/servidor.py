"""Servidor MCP da central de salas: tools, resource e criação do MCPServer."""

from mcp.server.mcpserver import MCPServer, RequestStateSecurity
from pydantic import BaseModel

from .dominio import DIR_DADOS, Estado, carregar
from .mensagens import DESC_LISTAR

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


def listar_salas() -> ListaDeSalas:
    return ListaDeSalas(
        salas=[
            SalaOut(id=s.id, nome=s.nome, capacidade=s.capacidade, recursos=list(s.recursos))
            for s in _estado.salas
        ]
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
    servidor.resource("politica://uso", mime_type="text/markdown")(politica_de_uso)
    return servidor
