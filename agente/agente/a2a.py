"""Lado A2A do agente: o app Starlette servido pelo uvicorn."""

from starlette.applications import Starlette


def criar_app(url: str) -> Starlette:
    """Monta o app do agente. `url` é o endpoint do servidor MCP que a ponte usa."""
    return Starlette(routes=[])
