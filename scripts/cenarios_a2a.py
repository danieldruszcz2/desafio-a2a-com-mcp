"""Ferramenta de ensaio manual do agente A2A. Só biblioteca padrão, exceto o ciclo-mcp.

Uso:
    uv run --project agente python scripts/cenarios_a2a.py [--mcp URL] \\
        ciclo-mcp <sala> <hh:mm> <hh:mm> <resp> [--traceparent TP]

Opções globais:
    --agente URL   endereço do agente (padrão http://127.0.0.1:7300)
    --mcp URL      endpoint completo do servidor MCP (padrão http://127.0.0.1:7301/mcp)

Um horário hh:mm vira 2026-11-03Thh:mm:00-03:00, como em scripts/cenarios.py.

O ciclo-mcp faz o ciclo de pausa e retry direto no servidor MCP, com o cliente MCP do agente e sem o
agente no ar. Numa sessão, faz a descoberta e a chamada. Na pausa, lê a resposta da entrada padrão
(escolha=<sala> ou escolha=recusar) e faz o retry numa sessão nova, com o mesmo trace. Ele importa o
pacote do agente e por isso roda com o ambiente dele. O requestState nunca é impresso.
"""

import argparse
import asyncio
import importlib
import json
import sys
from pathlib import Path

from cenarios import horario

AGENTE_PADRAO = "http://127.0.0.1:7300"
MCP_PADRAO = "http://127.0.0.1:7301/mcp"
DIR_REPO = Path(__file__).resolve().parents[1]
DIR_AGENTE = DIR_REPO / "agente"
MODULOS_DO_AGENTE = ("mcp.types", "agente.cliente_mcp", "agente.mensagens", "agente.pedido", "agente.trace")
PERGUNTA = "resposta (escolha=<sala> ou escolha=recusar): "


def texto_pedido(sala: str, inicio: str, fim: str, responsavel: str) -> str:
    return f"reservar sala={sala} inicio={horario(inicio)} fim={horario(fim)} responsavel={responsavel}"


# --- ciclo-mcp -----------------------------------------------------------------------------

def _alternativas(pergunta) -> list[str] | None:
    """As salas do enum (ou do const) do campo sala, na ordem recebida."""
    esquema = getattr(getattr(pergunta, "params", None), "requested_schema", None)
    if not isinstance(esquema, dict):
        return None
    sala = (esquema.get("properties") or {}).get("sala") or {}
    if isinstance(sala.get("enum"), list):
        return [str(valor) for valor in sala["enum"]]
    if "const" in sala:
        return [str(sala["const"])]
    return None


def _primeira_linha(politica) -> str:
    conteudos = getattr(politica, "contents", None) or []
    texto = getattr(conteudos[0], "text", None) if conteudos else None
    if not isinstance(texto, str) or not texto.strip():
        return "politica sem texto"
    return texto.splitlines()[0]


def _imprimir_resultado(resultado) -> None:
    from mcp import types

    if isinstance(resultado, types.InputRequiredResult):
        print("resultType: input_required")
        return
    print(f"resultType: {resultado.result_type}")
    print(f"isError: {json.dumps(bool(resultado.is_error))}")
    if resultado.structured_content is not None:
        print(f"structuredContent: {json.dumps(resultado.structured_content, ensure_ascii=False)}")
        return
    for bloco in resultado.content:
        print(f"texto: {getattr(bloco, 'text', '')}")


def _falha(exc: BaseException) -> int:
    from agente import cliente_mcp

    print(f"falha: {cliente_mcp.classificar(exc) or type(exc).__name__}", file=sys.stderr)
    return 1


async def _ciclo(args) -> int:
    from mcp import types

    from agente import cliente_mcp, mensagens, pedido, trace

    lido = pedido.ler_pedido(texto_pedido(args.sala, args.inicio, args.fim, args.responsavel))
    if lido is None:
        print(mensagens.PEDIDO_INVALIDO, file=sys.stderr)
        return 1
    argumentos = lido.argumentos()
    valores = [] if args.traceparent is None else [args.traceparent]
    rastro = trace.ler_traceparent(valores) or trace.novo_trace()
    proibido = trace.span_recebido(valores)
    print(f"trace-id: {rastro.trace_id}")

    try:
        async with cliente_mcp.turno(args.mcp) as sessao:
            lista = await cliente_mcp.listar(sessao, trace.traceparent(rastro, proibido))
            print(f"tools: {', '.join(tool.name for tool in lista.tools)}")
            politica = await cliente_mcp.ler_politica(sessao, trace.traceparent(rastro, proibido))
            print(_primeira_linha(politica))
            resultado = await cliente_mcp.chamar(sessao, argumentos, trace.traceparent(rastro, proibido))
    except Exception as exc:
        return _falha(exc)

    if not isinstance(resultado, types.InputRequiredResult):
        _imprimir_resultado(resultado)
        return 0
    pendentes = resultado.input_requests or {}
    alternativas = _alternativas(next(iter(pendentes.values()))) if len(pendentes) == 1 else None
    if alternativas is None or resultado.request_state is None:
        print(f"falha: {mensagens.RESPOSTA_INESPERADA}", file=sys.stderr)
        return 1
    # A chave e o requestState ficam só nestas variáveis e voltam sem alteração no retry.
    (chave,) = pendentes
    estado = resultado.request_state
    print(mensagens.ALTERNATIVAS.format(", ".join(alternativas)), flush=True)

    print(PERGUNTA, end="", file=sys.stderr, flush=True)
    linha = sys.stdin.readline().strip()
    if not sys.stdin.isatty():
        print(linha, file=sys.stderr)
    resposta = pedido.ler_resposta(linha)
    if resposta is None:
        print("resposta fora do formato: o retry nao foi feito", file=sys.stderr)
        return 1
    if isinstance(resposta, pedido.Recusa):
        entrada = types.ElicitResult(action="decline")
    else:
        entrada = types.ElicitResult(action="accept", content={"sala": resposta.sala})

    try:
        async with cliente_mcp.turno(args.mcp) as sessao:
            final = await cliente_mcp.chamar(
                sessao,
                argumentos,
                trace.traceparent(rastro, proibido),
                input_responses={chave: entrada},
                request_state=estado,
            )
    except Exception as exc:
        return _falha(exc)
    _imprimir_resultado(final)
    return 0


def cmd_ciclo_mcp(args) -> int:
    # Só este subcomando usa o pacote do agente; os outros ficam na biblioteca padrão.
    sys.path.insert(0, str(DIR_AGENTE))
    try:
        for nome in MODULOS_DO_AGENTE:
            importlib.import_module(nome)
    except ImportError:
        print(
            "o ciclo-mcp importa o pacote do agente e roda com o ambiente dele:\n"
            "  uv run --project agente python scripts/cenarios_a2a.py [--mcp URL] ciclo-mcp ...",
            file=sys.stderr,
        )
        return 1
    return asyncio.run(_ciclo(args))


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--agente", default=AGENTE_PADRAO, help="endereco do agente")
    parser.add_argument("--mcp", default=MCP_PADRAO, help="endpoint completo do servidor MCP")
    sub = parser.add_subparsers(dest="comando", required=True)

    p = sub.add_parser("ciclo-mcp", help="pausa e retry direto no servidor MCP, com o cliente MCP do agente")
    p.add_argument("sala")
    p.add_argument("inicio", help="hh:mm, ou um horario ISO 8601 completo")
    p.add_argument("fim", help="hh:mm, ou um horario ISO 8601 completo")
    p.add_argument("responsavel")
    p.add_argument("--traceparent", help="header do pedido; ausente ou invalido, o trace e novo")
    p.set_defaults(func=cmd_ciclo_mcp)

    args = parser.parse_args()
    return args.func(args) or 0


if __name__ == "__main__":
    sys.exit(main())
