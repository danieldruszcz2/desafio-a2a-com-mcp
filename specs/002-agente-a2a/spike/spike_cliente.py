"""Spike: evidencia empirica para A1-A4 contra o cliente do mcp==2.3.0 instalado em agente/.venv.

Sobe o servidor MCP da feature 001 (via servidor_espiao.py, com o venv do servidor) na porta
7311, com uma chave de teste gerada aqui, e fala com ele pelo ClientSession do SDK sobre
Streamable HTTP. Um hook do httpx2 grava cada request como saiu (headers e corpo), e o stderr do
servidor e impresso com o prefixo [srv]. Nao faz parte da entrega.

Uso (a partir da raiz do repo):
    agente/.venv/Scripts/python.exe -I specs/002-agente-a2a/spike/spike_cliente.py .
"""

import asyncio
import http.server
import itertools
import json
import os
import secrets
import socket
import subprocess
import sys
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import httpx2
import mcp_types as types
from mcp import Client
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.shared.exceptions import MCPError
from mcp.shared.jsonrpc_dispatcher import JSONRPCDispatcher
from pydantic import TypeAdapter

REPO = Path(sys.argv[1]).resolve()
SPIKE = Path(__file__).resolve().parent
WIRE = REPO / "exemplos" / "wire"
PY_SERVIDOR = REPO / "servidor-mcp" / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
PORTA = 7311
PORTA_MUDA = 7312  # aceita conexao e nunca responde
PORTA_STUB = 7313  # responde HTTP fora do contrato
URL = f"http://127.0.0.1:{PORTA}/mcp"
SEGREDO = secrets.token_hex(32)  # chave de teste, gerada a cada execucao
INFO = types.Implementation(name="agente-central-de-salas", version="1.0.0")
CAPS_FORM = {"elicitation": {"form": {}}}


def tp() -> str:
    return f"00-{secrets.token_hex(16)}-{secrets.token_hex(8)}-01"


def dia(hora: str) -> str:
    return f"2026-11-03T{hora}:00-03:00"


def args(sala: str, ini: str, fim: str, resp: str) -> dict[str, str]:
    return {"sala": sala, "inicio": dia(ini), "fim": dia(fim), "responsavel": resp}


def achado(rotulo: str, valor: Any) -> None:
    texto = valor if isinstance(valor, str) else json.dumps(valor, ensure_ascii=False, sort_keys=False)
    print(f"[{rotulo}] {texto}", flush=True)


def descrever(exc: BaseException) -> str:
    """Tipo, codigo (se MCPError) e mensagem; desce em ExceptionGroup."""
    filhos = getattr(exc, "exceptions", None)
    if filhos:
        return f"{type(exc).__name__}({'; '.join(descrever(e) for e in filhos)})"
    codigo = f" code={exc.error.code}" if isinstance(exc, MCPError) else ""
    return f"{type(exc).__module__}.{type(exc).__name__}{codigo}: {str(exc)[:160]}"


# ----------------------------------------------------------------- servidor real (subprocesso)
class Servidor:
    def __init__(self) -> None:
        self.proc: subprocess.Popen | None = None
        self.linhas: list[str] = []
        self.lidas = 0

    def subir(self) -> None:
        env = {**os.environ, "REQUEST_STATE_SECRET": SEGREDO, "MCP_PORT": str(PORTA)}
        self.proc = subprocess.Popen(
            [str(PY_SERVIDOR), "-I", str(SPIKE / "servidor_espiao.py"), str(REPO)],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
        )
        threading.Thread(target=self._ler, args=(self.proc,), daemon=True).start()
        limite = time.monotonic() + 30
        while time.monotonic() < limite:
            try:
                socket.create_connection(("127.0.0.1", PORTA), timeout=0.5).close()
                return
            except OSError:
                time.sleep(0.1)
        raise SystemExit("servidor nao subiu")

    def _ler(self, proc: subprocess.Popen) -> None:
        assert proc.stderr is not None
        for linha in proc.stderr:
            self.linhas.append(linha.rstrip("\n"))

    def derrubar(self) -> None:
        if self.proc is None:
            return
        # O python.exe do venv no Windows e um lancador que cria o interpretador como filho:
        # matar a arvore inteira evita um processo orfao segurando a porta.
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(self.proc.pid), "/T", "/F"], capture_output=True)
        else:
            self.proc.terminate()
        self.proc.wait(timeout=10)
        self.proc = None
        limite = time.monotonic() + 10
        while time.monotonic() < limite:
            try:
                socket.create_connection(("127.0.0.1", PORTA), timeout=0.3).close()
                time.sleep(0.1)
            except OSError:
                return

    def despejar(self) -> None:
        time.sleep(0.2)
        for linha in self.linhas[self.lidas :]:
            if not linha.startswith("espiao ouvindo"):
                print(f"[srv] {linha}", flush=True)
        self.lidas = len(self.linhas)


SRV = Servidor()


# ----------------------------------------------------------------- captura do wire no cliente
WIRE_CAP: list[dict[str, Any]] = []


async def gravar(request: httpx2.Request) -> None:
    corpo = await request.aread()
    try:
        dados = json.loads(corpo) if corpo else None
    except ValueError:
        dados = corpo.decode(errors="replace")
    WIRE_CAP.append({"headers": dict(request.headers), "corpo": dados})


def ultimo(n: int = 1) -> list[dict[str, Any]]:
    return WIRE_CAP[-n:]


def ultimo_call() -> dict[str, Any]:
    return next(c for c in reversed(WIRE_CAP) if (c["corpo"] or {}).get("method") == "tools/call")


class SessaoForm(ClientSession):
    """Anuncia so elicitation em form mode, sem callback que responda sozinho."""

    def _build_capabilities(self, version: str) -> types.ClientCapabilities:
        return types.ClientCapabilities(elicitation=types.ElicitationCapability(form=types.FormElicitationCapability()))


def descoberta_local() -> types.DiscoverResult:
    # Mesmo valor que o Client sintetiza com mode="2026-07-28": fixa a versao sem server/discover.
    return types.DiscoverResult(
        supported_versions=["2026-07-28"],
        capabilities=types.ServerCapabilities(),
        result_type="complete",
        ttl_ms=0,
        cache_scope="public",
    )


@asynccontextmanager
async def sessao(cls=SessaoForm, callback=None, timeout: float | None = 5.0, url: str = URL):
    http = httpx2.AsyncClient(event_hooks={"request": [gravar]}, timeout=httpx2.Timeout(30.0, read=300.0))
    async with http:
        async with streamable_http_client(url, http_client=http) as (leitura, escrita):
            async with cls(
                leitura, escrita, client_info=INFO, elicitation_callback=callback, read_timeout_seconds=timeout
            ) as s:
                s.adopt(descoberta_local())
                yield s


CHAMADAS_CALLBACK: list[str] = []


async def callback_que_responde(context, params) -> types.ElicitResult:
    CHAMADAS_CALLBACK.append(params.message)
    return types.ElicitResult(action="accept", content={"sala": "sala-mirante"})


# ----------------------------------------------------------------- stubs fora do contrato
def servidor_mudo() -> socket.socket:
    s = socket.socket()
    s.bind(("127.0.0.1", PORTA_MUDA))
    s.listen()
    presos: list[socket.socket] = []

    def aceitar() -> None:
        while True:
            try:
                c, _ = s.accept()
                presos.append(c)  # nunca responde
            except OSError:
                return

    threading.Thread(target=aceitar, daemon=True).start()
    return s


class Stub(http.server.BaseHTTPRequestHandler):
    modo = "json-invalido"

    def do_POST(self) -> None:  # noqa: N802
        corpo = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        m = Stub.modo
        if m == "json-invalido":
            status, tipo, saida = 200, "application/json", b"isto nao e json"
        elif m == "html-500":
            status, tipo, saida = 500, "text/html", b"<h1>erro</h1>"
        elif m == "texto-200":
            status, tipo, saida = 200, "text/plain", b"ok"
        elif m == "resulttype-desconhecido":
            status, tipo = 200, "application/json"
            saida = json.dumps({"jsonrpc": "2.0", "id": corpo["id"], "result": {"resultType": "xpto"}}).encode()
        else:  # erro-jsonrpc-400
            status, tipo = 400, "application/json"
            saida = json.dumps(
                {"jsonrpc": "2.0", "id": corpo["id"], "error": {"code": -32099, "message": "segredo", "data": {"x": 1}}}
            ).encode()
        self.send_response(status)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(saida)))
        self.end_headers()
        self.wfile.write(saida)

    def log_message(self, *a) -> None:
        pass


# ----------------------------------------------------------------- experimentos
def meta_sem_trace(cap: dict[str, Any]) -> dict[str, Any]:
    meta = dict((cap["corpo"] or {}).get("params", {}).get("_meta", {}))
    meta.pop("traceparent", None)
    return meta


def headers_mcp(cap: dict[str, Any]) -> dict[str, str]:
    h = cap["headers"]
    return {k: h[k] for k in ("mcp-protocol-version", "mcp-method", "mcp-name", "accept", "content-type") if k in h}


async def a1() -> tuple[str, str]:
    meta_w01 = json.loads((WIRE / "01-tools-list.json").read_text(encoding="utf-8"))["request"]["body"]["params"]["_meta"]
    meta_w01.pop("traceparent")

    # Capability com o callback padrao do SDK: anuncia form e url.
    async with sessao(cls=ClientSession, callback=callback_que_responde) as s:
        await s.list_tools(params=types.PaginatedRequestParams(_meta={"traceparent": tp()}))
        achado("A1 caps com callback (ClientSession)", meta_sem_trace(ultimo()[0])["io.modelcontextprotocol/clientCapabilities"])

    # Sem callback: nao anuncia elicitation, e o conflito vira -32021.
    async with sessao(cls=ClientSession, callback=None) as s:
        await s.list_tools(params=types.PaginatedRequestParams(_meta={"traceparent": tp()}))
        achado("A1 caps sem callback", meta_sem_trace(ultimo()[0])["io.modelcontextprotocol/clientCapabilities"])
        try:
            await s.call_tool(
                "reservar_sala", args("sala-garagem", "14:00", "15:00", "Marty"),
                meta={"traceparent": tp()}, allow_input_required=True,
            )
            achado("A1 conflito sem capability", "nao deu erro")
        except MCPError as e:
            achado("A1 conflito sem capability", {"code": e.error.code, "message": e.error.message, "data": e.error.data})
        # _meta passado pelo chamador nao muda a capability: o carimbo do SDK sobrescreve.
        await s.list_tools(params=types.PaginatedRequestParams(_meta={"io.modelcontextprotocol/clientCapabilities": CAPS_FORM}))
        achado("A1 caps via meta do chamador", meta_sem_trace(ultimo()[0])["io.modelcontextprotocol/clientCapabilities"])
    SRV.despejar()

    # SessaoForm: capability exata e input_required cru.
    async with sessao() as s:
        await s.list_tools(params=types.PaginatedRequestParams(_meta={"traceparent": tp()}))
        meta = meta_sem_trace(ultimo()[0])
        achado("A1 caps SessaoForm", meta["io.modelcontextprotocol/clientCapabilities"])
        achado("A1 _meta SessaoForm igual ao W01 (sem traceparent)", meta == meta_w01)
        try:
            await s.call_tool("reservar_sala", args("sala-garagem", "14:00", "15:00", "Marty"), meta={"traceparent": tp()})
        except RuntimeError as e:
            achado("A1 sem allow_input_required", f"RuntimeError: {e}")
        r = await s.call_tool(
            "reservar_sala", args("sala-garagem", "14:00", "15:00", "Marty"),
            meta={"traceparent": tp()}, allow_input_required=True,
        )
        chave = next(iter(r.input_requests or {}))
        pedido = r.input_requests[chave]
        achado("A1 cru tipo", type(r).__name__)
        achado("A1 cru chave", chave)
        achado("A1 cru metodo e modo", [pedido.method, pedido.params.mode])
        achado("A1 cru enum", pedido.params.requested_schema["properties"]["sala"].get("enum"))
        achado("A1 cru requestState prefixo", (r.request_state or "")[:3])
        achado("A1 callback chamado", len(CHAMADAS_CALLBACK))
    SRV.despejar()

    # A armadilha: o Client de alto nivel com callback responde sozinho e refaz a chamada.
    CHAMADAS_CALLBACK.clear()
    async with Client(URL, mode="2026-07-28", client_info=INFO, elicitation_callback=callback_que_responde, cache=None) as c:
        r = await c.call_tool("reservar_sala", args("sala-fusca", "16:00", "17:00", "Lorraine"))
        achado("A1 armadilha Client.call_tool", {"callback": len(CHAMADAS_CALLBACK), "resultado": r.structured_content})
    SRV.despejar()
    return "", ""


async def a2_a3() -> None:
    trace = secrets.token_hex(16)
    async with sessao() as s:
        await s.list_tools(params=types.PaginatedRequestParams(_meta={"traceparent": f"00-{trace}-{secrets.token_hex(8)}-01"}))
        await s.read_resource("politica://uso", meta={"traceparent": f"00-{trace}-{secrets.token_hex(8)}-01"})
        arg = args("sala-garagem", "14:00", "15:00", "George")
        r = await s.call_tool(
            "reservar_sala", arg, meta={"traceparent": f"00-{trace}-{secrets.token_hex(8)}-01"}, allow_input_required=True,
        )
        chave = next(iter(r.input_requests or {}))
        estado = r.request_state
        r2 = await s.call_tool(
            "reservar_sala", arg,
            input_responses={chave: types.ElicitResult(action="accept", content={"sala": "sala-fusca"})},
            request_state=estado,
            meta={"traceparent": f"00-{trace}-{secrets.token_hex(8)}-01"},
            allow_input_required=True,
        )
        caps = ultimo(4)
        for cap in caps:
            corpo = cap["corpo"]
            achado(f"A2 wire {corpo['method']} id={corpo['id']}", {"headers": headers_mcp(cap), "_meta": corpo["params"]["_meta"]})
        retry = caps[-1]["corpo"]["params"]
        achado("A3 retry inputResponses", retry["inputResponses"])
        achado("A3 retry requestState identico", retry["requestState"] == estado)
        achado("A3 retry arguments identicos", retry["arguments"] == arg)
        achado("A3 retry resultado", {"tipo": type(r2).__name__, "isError": r2.is_error, "structured": r2.structured_content})
        ids = [c["corpo"]["id"] for c in caps]
        achado("A2 ids da sequencia", ids)
        spans = [c["corpo"]["params"]["_meta"]["traceparent"].split("-")[2] for c in caps]
        achado("A2 trace-id unico e spans distintos", len({c["corpo"]["params"]["_meta"]["traceparent"].split("-")[1] for c in caps}) == 1 and len(set(spans)) == 4)
    SRV.despejar()

    # Recusa: decline sem content.
    async with sessao() as s:
        arg = args("sala-garagem", "14:30", "15:30", "Biff")
        r = await s.call_tool("reservar_sala", arg, meta={"traceparent": tp()}, allow_input_required=True)
        chave = next(iter(r.input_requests or {}))
        r2 = await s.call_tool(
            "reservar_sala", arg, input_responses={chave: types.ElicitResult(action="decline")},
            request_state=r.request_state, meta={"traceparent": tp()}, allow_input_required=True,
        )
        achado("A3 decline inputResponses no wire", ultimo_call()["corpo"]["params"]["inputResponses"])
        achado("A3 decline resultado", {"isError": r2.is_error, "structured": r2.structured_content})

        # Erro de JSON-RPC: requestState adulterado.
        r = await s.call_tool("reservar_sala", args("sala-garagem", "14:00", "15:00", "Doc"), meta={"traceparent": tp()}, allow_input_required=True)
        chave = next(iter(r.input_requests or {}))
        adulterado = r.request_state[:-6] + ("AAAAAA" if not r.request_state.endswith("AAAAAA") else "BBBBBB")
        try:
            await s.call_tool(
                "reservar_sala", args("sala-garagem", "14:00", "15:00", "Doc"),
                input_responses={chave: types.ElicitResult(action="accept", content={"sala": "sala-fusca"})},
                request_state=adulterado, meta={"traceparent": tp()}, allow_input_required=True,
            )
        except MCPError as e:
            achado("A3 erro JSON-RPC (adulterado)", descrever(e))

        # isError da tool chega como CallToolResult, sem excecao.
        r = await s.call_tool("reservar_sala", args("sala-delorean", "09:00", "10:00", "Doc"), meta={"traceparent": tp()}, allow_input_required=True)
        achado("A3 isError", {"tipo": type(r).__name__, "isError": r.is_error, "texto": r.content[0].text})
    SRV.despejar()


class DespachanteComIds(JSONRPCDispatcher):
    """Cunha cada id de JSON-RPC num contador do processo, pela opcao publica request_id."""

    def __init__(self, leitura, escrita, ids) -> None:
        super().__init__(leitura, escrita)
        self._ids = ids

    async def send_raw_request(self, method, params, opts=None, **kw):
        return await super().send_raw_request(method, params, {**(opts or {}), "request_id": next(self._ids)}, **kw)


IDS_DO_PROCESSO = itertools.count(1)
ADAPTADOR_CALL = TypeAdapter(types.CallToolResult | types.InputRequiredResult)


@asynccontextmanager
async def turno(url: str = URL, timeout: float = 5.0):
    """Uma sessao por turno de Task, aberta e fechada na mesma tarefa, com ids do processo."""
    http = httpx2.AsyncClient(event_hooks={"request": [gravar]}, timeout=httpx2.Timeout(30.0, read=300.0))
    async with http:
        async with streamable_http_client(url, http_client=http) as (leitura, escrita):
            despachante = DespachanteComIds(leitura, escrita, IDS_DO_PROCESSO)
            async with SessaoForm(dispatcher=despachante, client_info=INFO, read_timeout_seconds=timeout) as s:
                s.adopt(descoberta_local())
                yield s


async def chamar(s: ClientSession, nome: str, argumentos: dict, **kw):
    """tools/call pelo send_request publico: sem o tools/list escondido do validate_tool_result."""
    req = types.CallToolRequest(params=types.CallToolRequestParams(name=nome, arguments=argumentos, **kw))
    return await s.send_request(req, ADAPTADOR_CALL)


async def a3_restart() -> None:
    # Mesma sessao, ociosa durante o restart (nenhum request no ar quando o servidor cai).
    async with sessao() as s:
        await s.list_tools(params=types.PaginatedRequestParams(_meta={"traceparent": tp()}))
        arg = args("sala-fusca", "16:00", "17:00", "Jennifer")
        r = await s.call_tool("reservar_sala", arg, meta={"traceparent": tp()}, allow_input_required=True)
        chave = next(iter(r.input_requests or {}))
        escolha = r.input_requests[chave].params.requested_schema["properties"]["sala"]["enum"][0]
        SRV.despejar()
        SRV.derrubar()
        SRV.subir()
        achado("A3 restart (sessao ociosa)", "servidor reiniciado com a mesma chave entre a pausa e o retry")
        try:
            r2 = await s.call_tool(
                "reservar_sala", arg, input_responses={chave: types.ElicitResult(action="accept", content={"sala": escolha})},
                request_state=r.request_state, meta={"traceparent": tp()}, allow_input_required=True,
            )
            achado("A3 retry depois do restart, mesma sessao", {"isError": r2.is_error, "structured": r2.structured_content, "texto": r2.content[0].text if r2.content else None})
        except Exception as e:  # noqa: BLE001
            achado("A3 retry depois do restart, mesma sessao", descrever(e))
    SRV.despejar()

    # Turnos: a pausa num turno, o restart, e o retry num turno novo (sessao nova).
    pausa = {}
    async with turno() as s:
        await s.list_tools(params=types.PaginatedRequestParams(_meta={"traceparent": tp()}))
        await s.read_resource("politica://uso", meta={"traceparent": tp()})
        arg = args("sala-garagem", "14:00", "15:00", "Marty")
        r = await chamar(s, "reservar_sala", arg, _meta={"traceparent": tp()})
        pausa = {"arg": arg, "chave": next(iter(r.input_requests)), "estado": r.request_state}
    SRV.despejar()
    SRV.derrubar()
    SRV.subir()
    async with turno() as s:
        r2 = await chamar(
            s, "reservar_sala", pausa["arg"],
            input_responses={pausa["chave"]: types.ElicitResult(action="accept", content={"sala": "sala-fusca"})},
            request_state=pausa["estado"], _meta={"traceparent": tp()},
        )
        achado("A3 retry depois do restart, turno novo", {"tipo": type(r2).__name__, "isError": r2.is_error, "sala": r2.structured_content["sala"]})
    achado("A4 ids dos dois turnos (contador do processo)", [c["corpo"]["id"] for c in WIRE_CAP[-4:]])
    achado("A4 metodos dos dois turnos", [c["corpo"]["method"] for c in WIRE_CAP[-4:]])
    SRV.despejar()


async def a3_sem_servidor() -> None:
    """Falha de conexao numa sessao longa e num turno."""
    # Sessao longa: a falha derruba a sessao, e ela nao volta quando o servidor sobe.
    SRV.derrubar()
    saida = "limpa"
    try:
        async with sessao() as s:
            t0 = time.monotonic()
            try:
                await s.list_tools(params=types.PaginatedRequestParams(_meta={"traceparent": tp()}))
            except BaseException as e:  # noqa: BLE001 - so para observar; o codigo do agente nao captura CancelledError
                achado("A3 sessao longa sem servidor: na chamada", f"{descrever(e)} em {time.monotonic() - t0:.1f}s")
            SRV.subir()
            try:
                await s.list_tools(params=types.PaginatedRequestParams(_meta={"traceparent": tp()}))
                achado("A3 sessao longa: depois de o servidor subir", "funcionou")
            except Exception as e:  # noqa: BLE001
                achado("A3 sessao longa: depois de o servidor subir", descrever(e))
    except Exception as e:  # noqa: BLE001
        saida = descrever(e)
    achado("A3 sessao longa: saida do async with", saida)
    SRV.despejar()

    # Turno: o resultado e decidido dentro do bloco; a queda do transporte sai no fim do bloco.
    SRV.derrubar()
    desfecho = None
    t0 = time.monotonic()
    try:
        async with turno() as s:
            try:
                await s.list_tools(params=types.PaginatedRequestParams(_meta={"traceparent": tp()}))
                desfecho = "ok"
            except MCPError as e:
                desfecho = f"MCPError {e.error.code}"
    except Exception as e:  # noqa: BLE001
        achado("A3 turno sem servidor: saida do async with", f"{descrever(e)} em {time.monotonic() - t0:.1f}s")
    achado("A3 turno sem servidor: desfecho decidido dentro do bloco", desfecho)
    SRV.subir()
    async with turno() as s:
        await s.list_tools(params=types.PaginatedRequestParams(_meta={"traceparent": tp()}))
        achado("A3 turno seguinte com o servidor de volta", "funcionou")

    # Excecao levantada dentro do bloco sai embrulhada em ExceptionGroup pelo task group.
    try:
        async with turno() as s:
            raise MCPError(code=-32602, message="levantado dentro do bloco")
    except Exception as e:  # noqa: BLE001
        achado("A3 MCPError levantado dentro do async with", descrever(e))
    SRV.despejar()


async def a3_timeout_e_fora_do_contrato() -> None:
    muda = servidor_mudo()
    try:
        async with sessao(url=f"http://127.0.0.1:{PORTA_MUDA}/mcp", timeout=2.0) as s:
            for i in range(2):
                t0 = time.monotonic()
                try:
                    await s.list_tools(params=types.PaginatedRequestParams(_meta={"traceparent": tp()}))
                except BaseException as e:  # noqa: BLE001
                    achado(f"A3 timeout tentativa {i + 1}", f"{descrever(e)} em {time.monotonic() - t0:.1f}s")
    finally:
        muda.close()

    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", PORTA_STUB), Stub)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        for modo in ("json-invalido", "html-500", "texto-200", "resulttype-desconhecido", "erro-jsonrpc-400"):
            Stub.modo = modo
            async with sessao(url=f"http://127.0.0.1:{PORTA_STUB}/mcp", timeout=2.0) as s:
                try:
                    r = await s.call_tool("reservar_sala", args("sala-porao", "09:00", "10:00", "Doc"), meta={"traceparent": tp()}, allow_input_required=True)
                    achado(f"A3 fora do contrato {modo}", f"sem excecao: {type(r).__name__}")
                except BaseException as e:  # noqa: BLE001
                    achado(f"A3 fora do contrato {modo}", descrever(e))
    finally:
        httpd.shutdown()


async def a4() -> None:
    # Ids por sessao: cada sessao nova recomeca do 1.
    for n in (1, 2):
        async with sessao() as s:
            await s.list_tools(params=types.PaginatedRequestParams(_meta={"traceparent": tp()}))
            achado(f"A4 primeira id da sessao {n}", ultimo()[0]["corpo"]["id"])

    # Uma sessao, duas Tasks concorrentes: ids distintos e pausas independentes.
    async with sessao() as s:
        async def tarefa(sala: str, ini: str, fim: str, resp: str):
            await s.list_tools(params=types.PaginatedRequestParams(_meta={"traceparent": tp()}))
            return await s.call_tool("reservar_sala", args(sala, ini, fim, resp), meta={"traceparent": tp()}, allow_input_required=True)

        inicio = len(WIRE_CAP)
        ra, rb = await asyncio.gather(
            tarefa("sala-fusca", "16:00", "17:00", "Lorraine"),
            tarefa("sala-garagem", "14:00", "15:00", "Marty"),
        )
        ids = [c["corpo"]["id"] for c in WIRE_CAP[inicio:]]
        achado("A4 ids concorrentes na mesma sessao", ids)
        achado("A4 pausas independentes", {
            "a_enum": ra.input_requests[next(iter(ra.input_requests))].params.requested_schema["properties"]["sala"]["enum"],
            "b_enum": rb.input_requests[next(iter(rb.input_requests))].params.requested_schema["properties"]["sala"]["enum"],
            "estados_distintos": ra.request_state != rb.request_state,
        })
    SRV.despejar()

    # validate_tool_result: sessao que nunca listou as tools faz um tools/list escondido.
    async with sessao() as s:
        inicio = len(WIRE_CAP)
        await s.call_tool("reservar_sala", args("sala-aquario", "11:00", "12:00", "Doc"), meta={"traceparent": tp()}, allow_input_required=True)
        metodos = [(c["corpo"]["method"], "traceparent" in c["corpo"]["params"].get("_meta", {})) for c in WIRE_CAP[inicio:]]
        achado("A4 sessao sem tools/list: requests emitidos (metodo, com traceparent)", metodos)
    SRV.despejar()


async def main() -> None:
    SRV.subir()
    try:
        await a1()
        await a2_a3()
        await a4()
        await a3_timeout_e_fora_do_contrato()
        await a3_restart()
        await a3_sem_servidor()
    finally:
        SRV.derrubar()
        SRV.despejar()


if __name__ == "__main__":
    asyncio.run(main())
