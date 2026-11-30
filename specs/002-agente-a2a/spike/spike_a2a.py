"""Spike: evidencia empirica para A6-A8 com starlette==1.7.0 e uvicorn==0.54.0 de agente/.venv.

A6: rotas, header traceparent e host de bind (127.0.0.1 x localhost, que no Windows tenta ::1
primeiro). A7: duas continuacoes da mesma Task ao mesmo tempo. A8: validacao do traceparent pelo
W3C Trace Context. Sobe uvicorn em threads, fala HTTP com urllib (como o validador). Nao faz
parte da entrega.

Uso (a partir da raiz do repo):
    agente/.venv/Scripts/python.exe -I specs/002-agente-a2a/spike/spike_a2a.py
"""

import asyncio
import json
import os
import re
import secrets
import socket
import threading
import time
import urllib.error
import urllib.request
from typing import Any

import uvicorn
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route


def achado(rotulo: str, valor: Any) -> None:
    print(f"[{rotulo}] {valor if isinstance(valor, str) else json.dumps(valor, ensure_ascii=False)}", flush=True)


# ----------------------------------------------------------------- A8: traceparent
_TP = re.compile(r"([0-9a-f]{2})-([0-9a-f]{32})-([0-9a-f]{16})-([0-9a-f]{2})")


def ler_traceparent(valores: list[str]) -> tuple[str, str] | None:
    """(trace_id, flags) de um header valido, ou None. Mais de um header conta como invalido."""
    if len(valores) != 1:
        return None
    valor = valores[0].strip()
    m = _TP.match(valor)
    if m is None:
        return None
    versao, trace_id, span_id, flags = m.groups()
    if versao == "ff" or trace_id == "0" * 32 or span_id == "0" * 16:
        return None
    if versao == "00" and len(valor) != 55:
        return None
    if versao != "00" and len(valor) > 55 and valor[55] != "-":
        return None
    # So o bit sampled e definido na versao 00; os outros saem zerados.
    return trace_id, f"{int(flags, 16) & 0x01:02x}"


def novo_span(proibido: str | None = None) -> str:
    while True:
        span = secrets.token_hex(8)
        if span != "0" * 16 and span != proibido:
            return span


def a8() -> None:
    t, s = "4bf92f3577b34da6a3ce929d0e0e4736", "00f067aa0ba902b7"
    casos = {
        "valido W08": [f"00-{t}-{s}-01"],
        "flags 00": [f"00-{t}-{s}-00"],
        "flags ff (bits reservados)": [f"00-{t}-{s}-ff"],
        "maiusculo": [f"00-{t.upper()}-{s}-01"],
        "trace-id zerado": [f"00-{'0' * 32}-{s}-01"],
        "span-id zerado": [f"00-{t}-{'0' * 16}-01"],
        "versao ff": [f"ff-{t}-{s}-01"],
        "versao 00 com campo extra": [f"00-{t}-{s}-01-extra"],
        "versao 01 com campo extra": [f"01-{t}-{s}-01-extra"],
        "versao 01 colada": [f"01-{t}-{s}-01extra"],
        "curto": [f"00-{t[:30]}-{s}-01"],
        "lixo": ["abc"],
        "dois headers": [f"00-{t}-{s}-01", f"00-{t}-{s}-01"],
        "ausente": [],
    }
    for nome, valores in casos.items():
        achado(f"A8 {nome}", ler_traceparent(valores))
    spans = {novo_span(s) for _ in range(1000)}
    achado("A8 1000 span-ids novos distintos e diferentes do recebido", len(spans) == 1000 and s not in spans)


# ----------------------------------------------------------------- A6: rotas e bind
CARD = {"name": "Central de Salas", "supportedInterfaces": [{"url": "http://127.0.0.1:7300/a2a"}]}


async def card(request: Request) -> JSONResponse:
    return JSONResponse(CARD)


async def rpc(request: Request) -> JSONResponse:
    try:
        corpo = await request.json()
    except ValueError:
        return JSONResponse({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}})
    return JSONResponse({
        "jsonrpc": "2.0",
        "id": corpo.get("id"),
        "result": {"traceparent": request.headers.getlist("traceparent"), "metodo": corpo.get("method")},
    })


def app_base() -> Starlette:
    return Starlette(routes=[
        Route("/.well-known/agent-card.json", card, methods=["GET"]),
        Route("/a2a", rpc, methods=["POST"]),
    ])


def soquetes(porta: int) -> list[socket.socket]:
    """Um socket em 127.0.0.1 e outro em ::1 (este, se o IPv6 de loopback existir)."""
    criados = []
    for familia, endereco in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")):
        s = socket.socket(familia, socket.SOCK_STREAM)
        if os.name != "nt":
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        if familia == socket.AF_INET6:
            s.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
        try:
            s.bind((endereco, porta))
        except OSError as e:
            achado(f"A6 bind {endereco}", f"falhou: {e}")
            s.close()
            continue
        criados.append(s)
    return criados


class Servidor:
    def __init__(self, app, porta: int, *, host: str | None = None, com_soquetes: bool = False) -> None:
        self.config = uvicorn.Config(app, host=host or "127.0.0.1", port=porta, log_level="warning", access_log=False)
        self.server = uvicorn.Server(self.config)
        self.socks = soquetes(porta) if com_soquetes else None
        self.thread = threading.Thread(target=lambda: asyncio.run(self.server.serve(sockets=self.socks)), daemon=True)

    def __enter__(self):
        self.thread.start()
        limite = time.monotonic() + 10
        while not self.server.started and time.monotonic() < limite:
            time.sleep(0.05)
        return self

    def __exit__(self, *a) -> None:
        self.server.should_exit = True
        self.thread.join(timeout=10)


def get(url: str) -> tuple[int, float]:
    t0 = time.monotonic()
    with urllib.request.urlopen(url, timeout=30) as r:
        r.read()
        return r.status, round(time.monotonic() - t0, 2)


def post(url: str, corpo: bytes, headers: dict[str, str] | None = None) -> Any:
    req = urllib.request.Request(url, data=corpo, headers={"Content-Type": "application/json", **(headers or {})}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:80]


def a6() -> None:
    achado("A6 getaddrinfo localhost", [i[4][0] for i in socket.getaddrinfo("localhost", 7320, type=socket.SOCK_STREAM)])
    variantes = (
        ("host=127.0.0.1", 7320, {"host": "127.0.0.1"}),
        ("host=localhost", 7321, {"host": "localhost"}),
        ("sockets 127.0.0.1 + ::1", 7322, {"com_soquetes": True}),
    )
    for nome, porta, kw in variantes:
        with Servidor(app_base(), porta, **kw) as srv:
            escutando = sorted({s.getsockname()[0] for servidor in srv.server.servers for s in servidor.sockets})
            achado(f"A6 {nome}: escutando em", escutando)
            for alvo in ("127.0.0.1", "localhost"):
                try:
                    achado(f"A6 {nome}: GET card via {alvo} (status, segundos)", get(f"http://{alvo}:{porta}/.well-known/agent-card.json"))
                except Exception as e:  # noqa: BLE001
                    achado(f"A6 {nome}: GET card via {alvo}", f"erro: {e}")
            if nome.startswith("sockets"):
                base = f"http://127.0.0.1:{porta}"
                tp = "00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01"
                achado("A6 POST /a2a com traceparent", post(f"{base}/a2a", b'{"jsonrpc":"2.0","id":1,"method":"GetTask"}', {"traceparent": tp}))
                achado("A6 POST /a2a com header TraceParent (caixa mista)", post(f"{base}/a2a", b'{"jsonrpc":"2.0","id":2,"method":"x"}', {"TraceParent": tp}))
                achado("A6 POST /a2a sem traceparent", post(f"{base}/a2a", b'{"jsonrpc":"2.0","id":3,"method":"x"}'))
                achado("A6 POST /a2a corpo invalido", post(f"{base}/a2a", b"{nao json"))
                achado("A6 GET /a2a (metodo nao permitido)", get_status(f"{base}/a2a"))
                achado("A6 POST no card (metodo nao permitido)", post(f"{base}/.well-known/agent-card.json", b"{}"))
                achado("A6 caminho desconhecido", get_status(f"{base}/outro"))


def get_status(url: str) -> int:
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


# ----------------------------------------------------------------- A7: duas continuacoes da mesma Task
def app_concorrencia(atomico: bool) -> Starlette:
    tarefas = {"t1": "TASK_STATE_INPUT_REQUIRED"}
    retries = []

    async def continuar(request: Request) -> JSONResponse:
        await request.json()
        if atomico:
            # Confere e muda o estado sem nenhum await no meio: no laco do asyncio isso e atomico.
            if tarefas["t1"] != "TASK_STATE_INPUT_REQUIRED":
                return JSONResponse({"error": {"code": -32004}})
            tarefas["t1"] = "TASK_STATE_WORKING"
        else:
            if tarefas["t1"] != "TASK_STATE_INPUT_REQUIRED":
                return JSONResponse({"error": {"code": -32004}})
            await asyncio.sleep(0.05)  # qualquer await entre conferir e mudar abre a janela
            tarefas["t1"] = "TASK_STATE_WORKING"
        retries.append(1)
        await asyncio.sleep(0.5)  # o retry ao servidor MCP
        tarefas["t1"] = "TASK_STATE_COMPLETED"
        return JSONResponse({"result": {"state": tarefas["t1"]}})

    async def estado(request: Request) -> JSONResponse:
        return JSONResponse({"state": tarefas["t1"], "retries": len(retries)})

    return Starlette(routes=[Route("/a2a", continuar, methods=["POST"]), Route("/estado", estado)])


def a7() -> None:
    for atomico, porta in ((True, 7323), (False, 7324)):
        with Servidor(app_concorrencia(atomico), porta, host="127.0.0.1"):
            respostas: list[Any] = []

            def enviar() -> None:
                respostas.append(post(f"http://127.0.0.1:{porta}/a2a", b"{}")[1])

            threads = [threading.Thread(target=enviar) for _ in range(2)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            with urllib.request.urlopen(f"http://127.0.0.1:{porta}/estado", timeout=10) as r:
                final = json.loads(r.read())
            rotulo = "conferir e mudar sem await" if atomico else "await entre conferir e mudar"
            achado(f"A7 {rotulo}: respostas", sorted(json.dumps(x, sort_keys=True) for x in respostas))
            achado(f"A7 {rotulo}: retries disparados", final["retries"])


if __name__ == "__main__":
    a8()
    a6()
    a7()
