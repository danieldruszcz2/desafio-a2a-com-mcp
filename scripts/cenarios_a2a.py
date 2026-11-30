"""Ferramenta de ensaio manual do agente A2A. Só biblioteca padrão, exceto o ciclo-mcp.

Uso:
    python3 scripts/cenarios_a2a.py [--agente URL] card
    python3 scripts/cenarios_a2a.py [--agente URL] pedir <sala> <hh:mm> <hh:mm> <resp> [--traceparent TP]
    python3 scripts/cenarios_a2a.py [--agente URL] enviar <texto> [--task ID] [--context ID] [--traceparent TP]
    python3 scripts/cenarios_a2a.py [--agente URL] consultar <task>
    python3 scripts/cenarios_a2a.py [--agente URL] bruto <corpo> [--header NOME:VALOR ...]
    uv run --project agente python scripts/cenarios_a2a.py [--mcp URL] \\
        ciclo-mcp <sala> <hh:mm> <hh:mm> <resp> [--traceparent TP]

Opções globais:
    --agente URL   endereço do agente (padrão http://127.0.0.1:7300)
    --mcp URL      endpoint completo do servidor MCP (padrão http://127.0.0.1:7301/mcp)

Um horário hh:mm vira 2026-11-03Thh:mm:00-03:00, como em scripts/cenarios.py.

O card compara o Agent Card, campo a campo, com o exemplo de wire 07. O pedir e o enviar mandam um
SendMessage, e o consultar um GetTask, como o validador: messageId novo, role ROLE_USER e um id de
JSON-RPC novo por request. O bruto manda o corpo exatamente como foi dado. Todos imprimem o status
HTTP e o corpo e, quando a resposta traz uma Task, um resumo dela.

O ciclo-mcp faz o ciclo de pausa e retry direto no servidor MCP, com o cliente MCP do agente e sem o
agente no ar. Numa sessão, faz a descoberta e a chamada. Na pausa, lê a resposta da entrada padrão
(escolha=<sala> ou escolha=recusar) e faz o retry numa sessão nova, com o mesmo trace. Ele importa o
pacote do agente e por isso roda com o ambiente dele. O requestState nunca é impresso.
"""

import argparse
import asyncio
import importlib
import json
import secrets
import sys
import urllib.error
import urllib.request
from pathlib import Path

from cenarios import divergencias, exemplo, horario, post, relatar

AGENTE_PADRAO = "http://127.0.0.1:7300"
MCP_PADRAO = "http://127.0.0.1:7301/mcp"
CAMINHO_CARD = "/.well-known/agent-card.json"
CAMINHO_A2A = "/a2a"
EXEMPLO_CARD = "07"
DIR_REPO = Path(__file__).resolve().parents[1]
DIR_AGENTE = DIR_REPO / "agente"
MODULOS_DO_AGENTE = ("mcp.types", "agente.cliente_mcp", "agente.mensagens", "agente.pedido", "agente.trace")
PERGUNTA = "resposta (escolha=<sala> ou escolha=recusar): "


def texto_pedido(sala: str, inicio: str, fim: str, responsavel: str) -> str:
    return f"reservar sala={sala} inicio={horario(inicio)} fim={horario(fim)} responsavel={responsavel}"


# --- HTTP e saída --------------------------------------------------------------------------

def _requisitar(metodo: str, url: str, dados: bytes | None = None,
                cabecalhos: dict | None = None) -> tuple[int, str]:
    """Um request sem conversão do corpo. Devolve o status e o corpo da resposta como texto."""
    req = urllib.request.Request(url, data=dados, headers=cabecalhos or {}, method=metodo)
    try:
        with urllib.request.urlopen(req, timeout=30) as resposta:
            return resposta.status, resposta.read().decode()
    except urllib.error.HTTPError as erro:
        return erro.code, erro.read().decode()
    except urllib.error.URLError as erro:
        raise SystemExit(f"sem conexao com {url}: {erro}")


def _json_ou_texto(texto: str) -> dict:
    """Na mesma forma do post de scripts/cenarios.py: o JSON, ou o texto em _bruto."""
    try:
        return json.loads(texto)
    except json.JSONDecodeError:
        return {"_bruto": texto}


def _textos(objeto) -> str:
    if not isinstance(objeto, dict):
        return "-"
    return " ".join(str(parte.get("text", "")) for parte in objeto.get("parts") or [])


def _mostrar(status: int, corpo) -> None:
    print(f"HTTP {status}")
    if isinstance(corpo, dict) and set(corpo) == {"_bruto"}:
        print(corpo["_bruto"])
        return
    print(json.dumps(corpo, indent=2, ensure_ascii=False))
    resultado = corpo.get("result") if isinstance(corpo, dict) else None
    tarefa = resultado.get("task") if isinstance(resultado, dict) else None
    if isinstance(tarefa, dict):
        status_tarefa = tarefa.get("status") or {}
        print("resumo:")
        print(f"  id: {tarefa.get('id')}")
        print(f"  state: {status_tarefa.get('state')}")
        print(f"  mensagem: {_textos(status_tarefa.get('message'))}")
        for artifact in tarefa.get("artifacts") or []:
            print(f"  artifact {artifact.get('name')}: {_textos(artifact)}")


# --- card e A2A ----------------------------------------------------------------------------

def cmd_card(args) -> int:
    status, texto = _requisitar("GET", args.agente.rstrip("/") + CAMINHO_CARD)
    corpo = _json_ou_texto(texto)
    _mostrar(status, corpo)
    nome, dados = exemplo(EXEMPLO_CARD)
    igual = relatar(nome, divergencias(dados["response"]["body"], corpo))
    return 0 if status == 200 and igual else 1


def _mensagem(texto: str, task: str | None = None, context: str | None = None) -> dict:
    mensagem = {"messageId": f"msg-{secrets.token_hex(6)}", "role": "ROLE_USER", "parts": [{"text": texto}]}
    if task is not None:
        mensagem["taskId"] = task
    if context is not None:
        mensagem["contextId"] = context
    return mensagem


def _rpc(args, metodo: str, params: dict, traceparent: str | None = None) -> int:
    cabecalhos = {"Content-Type": "application/json"}
    if traceparent is not None:
        cabecalhos["traceparent"] = traceparent
    corpo = {"jsonrpc": "2.0", "id": secrets.token_hex(6), "method": metodo, "params": params}
    status, resposta = post(args.agente.rstrip("/") + CAMINHO_A2A, corpo, cabecalhos)
    _mostrar(status, resposta)
    return 0 if status == 200 else 1


def cmd_pedir(args) -> int:
    texto = texto_pedido(args.sala, args.inicio, args.fim, args.responsavel)
    return _rpc(args, "SendMessage", {"message": _mensagem(texto)}, args.traceparent)


def cmd_enviar(args) -> int:
    mensagem = _mensagem(args.texto, args.task, args.context)
    return _rpc(args, "SendMessage", {"message": mensagem}, args.traceparent)


def cmd_consultar(args) -> int:
    return _rpc(args, "GetTask", {"id": args.task})


def cmd_bruto(args) -> int:
    cabecalhos = {"Content-Type": "application/json"}
    for item in args.header:
        nome, separador, valor = item.partition(":")
        if not separador or not nome.strip():
            raise SystemExit(f"header fora do formato NOME:VALOR: {item}")
        cabecalhos[nome.strip()] = valor.strip()
    url = args.agente.rstrip("/") + CAMINHO_A2A
    status, texto = _requisitar("POST", url, args.corpo.encode("utf-8"), cabecalhos)
    _mostrar(status, _json_ou_texto(texto))
    return 0 if status == 200 else 1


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

    p = sub.add_parser("card", help="Agent Card comparado campo a campo com o exemplo 07")
    p.set_defaults(func=cmd_card)

    p = sub.add_parser("pedir", help="SendMessage sem taskId, com o pedido de reserva")
    p.add_argument("sala")
    p.add_argument("inicio", help="hh:mm, ou um horario ISO 8601 completo")
    p.add_argument("fim", help="hh:mm, ou um horario ISO 8601 completo")
    p.add_argument("responsavel")
    p.add_argument("--traceparent", help="header traceparent do request")
    p.set_defaults(func=cmd_pedir)

    p = sub.add_parser("enviar", help="SendMessage com um texto livre")
    p.add_argument("texto")
    p.add_argument("--task", help="taskId da mensagem")
    p.add_argument("--context", help="contextId da mensagem")
    p.add_argument("--traceparent", help="header traceparent do request")
    p.set_defaults(func=cmd_enviar)

    p = sub.add_parser("consultar", help="GetTask")
    p.add_argument("task")
    p.set_defaults(func=cmd_consultar)

    p = sub.add_parser("bruto", help="POST em /a2a com o corpo exatamente como foi dado")
    p.add_argument("corpo")
    p.add_argument("--header", action="append", default=[], metavar="NOME:VALOR",
                   help="header extra; pode repetir")
    p.set_defaults(func=cmd_bruto)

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
