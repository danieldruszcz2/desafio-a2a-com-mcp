"""Spike: evidencia empirica para R1-R10 contra mcp==2.3.0 instalado.

Roda servidores uvicorn em threads, fala HTTP com urllib, imprime cada achado.
Nao faz parte da entrega.
"""


import contextvars
import copy
import json
import secrets
import socket
import sys
import threading
import time
import urllib.error
import urllib.request
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Annotated, Any, Literal

import uvicorn
from mcp.server.elicitation import render_elicitation_schema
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
from mcp_types import INVALID_PARAMS, CallToolResult, TextContent
from mcp_types.methods import is_input_required
from pydantic import BaseModel, ConfigDict, Field, create_model

REPO = Path(sys.argv[1])
WIRE = REPO / "exemplos" / "wire"
DADOS = REPO / "dados"
FUSO = timezone(timedelta(hours=-3))
MSG_PERGUNTA = "A sala pedida esta ocupada nesse intervalo. Escolha uma alternativa."
SEM_ALT = "Sem alternativas disponiveis no intervalo"
INDISPONIVEL = "Sala escolhida indisponivel no intervalo"
SALA_INEXISTENTE = "Sala inexistente: {}"


def achado(rotulo: str, valor: Any) -> None:
    print(f"[{rotulo}] {json.dumps(valor, ensure_ascii=False) if not isinstance(valor, str) else valor}", flush=True)


# ---------------------------------------------------------------- R1: schema
def _sem_titulo(s: dict) -> None:
    s.pop("title", None)


def _const_vira_enum(s: dict) -> None:
    if "const" in s:
        s["enum"] = [s.pop("const")]


def schema_escolha(alternativas: list[str]) -> type[BaseModel]:
    return create_model(
        "EscolhaDeSala",
        __config__=ConfigDict(json_schema_extra=_sem_titulo),
        sala=(
            Literal[tuple(alternativas)],
            Field(title="Sala", description="Sala alternativa escolhida", json_schema_extra=_const_vira_enum),
        ),
    )


def schema_cru(alternativas: list[str]) -> type[BaseModel]:
    return create_model(
        "EscolhaDeSala",
        sala=(Literal[tuple(alternativas)], Field(title="Sala", description="Sala alternativa escolhida")),
    )


for alts in (["sala-fusca", "sala-mirante"], ["sala-mirante"]):
    achado(f"R1 cru {alts}", render_elicitation_schema(schema_cru(alts)))
    m1 = schema_cru(alts)
    try:
        m1.model_validate({"sala": "sala-aquario"})
    except Exception as e:
        achado("R1 Literal rejeita fora do enum", type(e).__name__)
for alts in (["sala-fusca", "sala-mirante"], ["sala-mirante"]):
    try:
        achado(f"R1 render {alts}", render_elicitation_schema(schema_escolha(alts)))
    except Exception as e:  # noqa: BLE001
        achado(f"R1 render {alts} ERRO", f"{type(e).__name__}: {e}")


# ---------------------------------------------------------------- dominio minimo
def instante(texto: str) -> datetime:
    t = texto[:-1] + "+00:00" if texto.endswith("Z") else texto
    d = datetime.fromisoformat(t)
    if d.tzinfo is None:
        raise ValueError("sem fuso")
    return d


class Estado:
    def __init__(self) -> None:
        self.salas = json.loads((DADOS / "salas.json").read_text(encoding="utf-8"))
        self.reservas = json.loads((DADOS / "reservas.json").read_text(encoding="utf-8"))
        self.prox = 3

    def sala(self, sid: str) -> dict | None:
        return next((s for s in self.salas if s["id"] == sid), None)

    def conflitos(self, sid: str, ini: str, fim: str) -> list[dict]:
        a, b = instante(ini), instante(fim)
        return [r for r in self.reservas if r["sala"] == sid and a < instante(r["fim"]) and instante(r["inicio"]) < b]

    def alternativas(self, sid: str, ini: str, fim: str) -> list[str]:
        cap = self.sala(sid)["capacidade"]
        cands = sorted(
            (s for s in self.salas if s["id"] != sid and s["capacidade"] >= cap),
            key=lambda s: (s["capacidade"], s["id"]),
        )
        return [s["id"] for s in cands if not self.conflitos(s["id"], ini, fim)][:3]

    def criar(self, sid: str, ini: str, fim: str, resp: str) -> str:
        rid = f"res-{self.prox:04d}"
        self.prox += 1
        self.reservas.append({"id": rid, "sala": sid, "inicio": ini, "fim": fim, "responsavel": resp})
        return rid


class SalaOut(BaseModel):
    id: str
    nome: str
    capacidade: int
    recursos: list[str]


class ListaDeSalas(BaseModel):
    salas: list[SalaOut]


class ReservaOut(BaseModel):
    reserva: str | None = None
    reservado: bool = True
    sala: str | None = None
    inicio: str | None = None
    fim: str | None = None
    responsavel: str | None = None
    politica: str | None = None
    motivo: str | None = None


class Livre(BaseModel):
    pass


class Falha(BaseModel):
    mensagem: str


_rodada: contextvars.ContextVar[dict | None] = contextvars.ContextVar("rodada", default=None)


def erro(msg: str) -> CallToolResult:
    return CallToolResult(content=[TextContent(type="text", text=msg)], is_error=True)


def montar(variante: str, chave: bytes | None, ttl: float = 600.0) -> tuple[MCPServer, Estado]:
    estado = Estado()
    seg = RequestStateSecurity(keys=[chave], ttl=ttl) if chave is not None else None
    middleware = []

    async def selar_ofertadas(ctx, call_next):  # type: ignore[no-untyped-def]
        if ctx.method != "tools/call":
            return await call_next(ctx)
        rodada: dict = {}
        params = ctx.params or {}
        bruto = params.get("requestState")
        if bruto is not None:
            try:
                env = json.loads(bruto)
                interno, ofertadas = env["sdk"], env["ofertadas"]
                assert isinstance(interno, str) and isinstance(ofertadas, list)
            except Exception:  # noqa: BLE001
                raise MCPError(code=INVALID_PARAMS, message="Invalid or expired requestState") from None
            rodada["ofertadas"] = ofertadas
            ctx = replace(ctx, params={**params, "requestState": interno})
        token = _rodada.set(rodada)
        try:
            resultado = await call_next(ctx)
        finally:
            _rodada.reset(token)
        achado(f"  mw tipo do resultado ({variante})", type(resultado).__name__)
        if is_input_required(resultado) and "ofertadas" in rodada:
            interno = resultado["requestState"] if isinstance(resultado, dict) else resultado.request_state
            envelope = json.dumps({"sdk": interno, "ofertadas": rodada["ofertadas"]}, separators=(",", ":"))
            if isinstance(resultado, dict):
                resultado = {**resultado, "requestState": envelope}
            else:
                resultado = resultado.model_copy(update={"request_state": envelope})
        return resultado

    if variante == "selada":
        middleware.append(selar_ofertadas)

    mcp = MCPServer("central-de-salas", version="1.0.0", request_state_security=seg, middleware=middleware)

    @mcp.tool(description="Lista todas as salas com capacidade e recursos.")
    def listar_salas() -> ListaDeSalas:
        return ListaDeSalas(salas=[SalaOut(**s) for s in estado.salas])

    async def escolha_de_sala(sala: str, inicio: str, fim: str):  # type: ignore[no-untyped-def]
        rodada = _rodada.get()
        if estado.sala(sala) is None:
            return Falha(mensagem=SALA_INEXISTENTE.format(sala))
        if variante == "selada" and rodada is not None and "ofertadas" in rodada:
            return Elicit(MSG_PERGUNTA, schema_escolha(rodada["ofertadas"]))
        if not estado.conflitos(sala, inicio, fim):
            return Livre()
        alts = estado.alternativas(sala, inicio, fim)
        if not alts:
            return Falha(mensagem=SEM_ALT)
        if rodada is not None:
            rodada["ofertadas"] = alts
        return Elicit(MSG_PERGUNTA, schema_escolha(alts))

    @mcp.tool(description="Reserva uma sala. Se o intervalo estiver ocupado, pergunta qual alternativa usar.")
    async def reservar_sala(
        sala: str,
        inicio: str,
        fim: str,
        responsavel: str,
        decisao: Annotated[ElicitationResult[Any], Resolve(escolha_de_sala)],
    ) -> ReservaOut:
        if isinstance(decisao, (DeclinedElicitation, CancelledElicitation)):
            achado(f"  R3 tool recebeu ({variante})", type(decisao).__name__)
            return ReservaOut(reservado=False, motivo="recusado")
        assert isinstance(decisao, AcceptedElicitation)
        dado = decisao.data
        achado(f"  R3 tool recebeu ({variante})", f"Accepted data={type(dado).__name__}:{dado!r}")
        if isinstance(dado, Falha):
            return erro(dado.mensagem)  # type: ignore[return-value]
        alvo = sala if isinstance(dado, Livre) else dado.sala
        if not isinstance(dado, Livre) and estado.conflitos(alvo, inicio, fim):
            return erro(INDISPONIVEL)  # type: ignore[return-value]
        rid = estado.criar(alvo, inicio, fim, responsavel)
        return ReservaOut(
            reserva=rid, sala=alvo, inicio=inicio, fim=fim, responsavel=responsavel, politica="2026-11-01"
        )

    @mcp.tool(description="ferramenta de teste do prefixo do ToolError")
    def explode() -> ReservaOut:
        from mcp.server.mcpserver.exceptions import ToolError

        raise ToolError(SALA_INEXISTENTE.format("sala-delorean"))

    @mcp.resource("politica://uso", mime_type="text/markdown")
    def politica() -> str:
        return (DADOS / "politica-de-uso.md").read_text(encoding="utf-8")

    return mcp, estado


# ---------------------------------------------------------------- HTTP harness
def porta_livre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Rodando:
    def __init__(self, mcp: MCPServer, wrap=None) -> None:  # type: ignore[no-untyped-def]
        self.porta = porta_livre()
        app = mcp.streamable_http_app(streamable_http_path="/mcp", json_response=True, stateless_http=True)
        if wrap is not None:
            app = wrap(app)
        self.srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=self.porta, log_level="error"))
        self.th = threading.Thread(target=self.srv.run, daemon=True)
        self.th.start()
        while not self.srv.started:
            time.sleep(0.05)
        self.url = f"http://localhost:{self.porta}/mcp"

    def parar(self) -> None:
        self.srv.should_exit = True
        self.th.join(5)


def post(url: str, corpo: dict, cab: dict) -> tuple[int, dict, dict]:
    req = urllib.request.Request(url, data=json.dumps(corpo).encode(), headers=cab, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, dict(r.headers), json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), json.loads(e.read().decode() or "{}")


CAPS = {"elicitation": {"form": {}}}


def mcp_req(url, metodo, params, nome=None, caps=None, omitir=None, cab_extra=None, rid=None):  # type: ignore[no-untyped-def]
    meta = {
        "io.modelcontextprotocol/protocolVersion": "2026-07-28",
        "io.modelcontextprotocol/clientInfo": {"name": "agente-central-de-salas", "version": "1.0.0"},
        "io.modelcontextprotocol/clientCapabilities": CAPS if caps is None else caps,
        "traceparent": "00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01",
    }
    if omitir:
        meta.pop(omitir)
    cab = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "MCP-Protocol-Version": "2026-07-28",
        "Mcp-Method": metodo,
    }
    if nome:
        cab["Mcp-Name"] = nome
    cab.update(cab_extra or {})
    corpo = {"jsonrpc": "2.0", "id": rid or secrets.token_hex(4), "method": metodo, "params": {**params, "_meta": meta}}
    return post(url, corpo, cab)


def h(hora: str) -> str:
    return f"2026-11-03T{hora}:00-03:00"


def reservar(url, sala, ini, fim, resp="Validador", **kw):  # type: ignore[no-untyped-def]
    return mcp_req(url, "tools/call", {"name": "reservar_sala", "arguments": {"sala": sala, "inicio": ini, "fim": fim, "responsavel": resp}}, "reservar_sala", **kw)


def retomar(url, sala, ini, fim, chave, resposta, estado, resp="Validador", respostas=None):  # type: ignore[no-untyped-def]
    p = {
        "name": "reservar_sala",
        "arguments": {"sala": sala, "inicio": ini, "fim": fim, "responsavel": resp},
        "inputResponses": respostas if respostas is not None else {chave: resposta},
        "requestState": estado,
    }
    return mcp_req(url, "tools/call", p, "reservar_sala")


def wire(n: str) -> dict:
    return json.loads(next(WIRE.glob(f"{n}-*.json")).read_text(encoding="utf-8"))


def resumo(resp: dict) -> Any:
    if "error" in resp:
        return {"error": resp["error"]}
    r = resp.get("result", {})
    out = {"resultType": r.get("resultType"), "isError": r.get("isError")}
    if r.get("content"):
        out["text"] = r["content"][0].get("text")
    if r.get("structuredContent") is not None:
        out["structured"] = r["structuredContent"]
    if r.get("inputRequests"):
        k = next(iter(r["inputRequests"]))
        out["key"] = k
        out["schema_sala"] = r["inputRequests"][k]["params"]["requestedSchema"]["properties"]["sala"]
    return out


def sem_volateis(resultado: dict) -> dict:
    r = copy.deepcopy(resultado)
    r.pop("requestState", None)
    if "inputRequests" in r:
        r["inputRequests"] = {"<chave>": v for v in r["inputRequests"].values()}
    return r


# ---------------------------------------------------------------- execucao
CHAVE = bytes.fromhex(secrets.token_hex(32))
achado("R4 codec aceita str? (str vira .encode())", "ver request_state.py:205")

mcp, est = montar("selada", CHAVE)
A = Rodando(mcp)
u = A.url

# R6 / FR-001 / FR-002
st, cab, r = mcp_req(u, "tools/list", {})
achado("R6 tools/list http", st)
achado("R6 content-type", cab.get("content-type"))
achado("R6 mcp-session-id presente?", any(k.lower() == "mcp-session-id" for k in cab))
w1 = wire("01")["response"]["body"]["result"]
achado("W01 tools iguais (deep)?", r["result"]["tools"][:1] == w1["tools"][:1] and r["result"]["tools"][2] == w1["tools"][2])
achado("W01 result iguais exceto tools?", {k: v for k, v in r["result"].items() if k != "tools" and k != "tools"} == {k: v for k, v in w1.items() if k != "tools"})
for i, t in enumerate(r["result"]["tools"]):
    if t["name"] in ("listar_salas", "reservar_sala") and t != w1["tools"][0 if t["name"] == "listar_salas" else 2]:
        achado(f"W01 diff {t['name']}", t)

# R9
st, _, r = mcp_req(u, "tools/call", {"name": "listar_salas", "arguments": {}}, "listar_salas")
res = r["result"]
achado("R9 json.loads(text)==structured", json.loads(res["content"][0]["text"]) == res["structuredContent"])
achado("R9 text == json.dumps(structured, indent=2)", res["content"][0]["text"] == json.dumps(res["structuredContent"], indent=2, ensure_ascii=False))

# R5 _meta
for omit in ("io.modelcontextprotocol/protocolVersion", "io.modelcontextprotocol/clientCapabilities"):
    st, _, r = mcp_req(u, "tools/call", {"name": "listar_salas", "arguments": {}}, "listar_salas", omitir=omit)
    achado(f"R5 sem {omit.split('/')[-1]}", {"http": st, "error": r.get("error")})
st, _, r = mcp_req(u, "tools/call", {"name": "listar_salas", "arguments": {}}, "listar_salas", cab_extra={"Mcp-Method": "tools/list"})
achado("R5 Mcp-Method divergente", {"http": st, "error": r.get("error")})
st, _, r = mcp_req(u, "tools/call", {"name": "listar_salas", "arguments": {}}, "reservar_sala")
achado("R5 Mcp-Name divergente", {"http": st, "error": r.get("error")})

# R8
st, _, r = mcp_req(u, "tools/call", {"name": "voar_delorean", "arguments": {}}, "voar_delorean")
achado("R8 tool inexistente", {"http": st, **resumo(r)})
st, _, r = mcp_req(u, "resources/read", {"uri": "politica://inexistente"}, "politica://inexistente")
achado("R8 resource inexistente", {"http": st, **resumo(r)})
st, _, r = mcp_req(u, "resources/read", {"uri": "politica://uso"}, "politica://uso")
achado("W05 igual?", r["result"] == wire("05")["response"]["body"]["result"])

# isError: CallToolResult vs ToolError
st, _, r = reservar(u, "sala-delorean", h("09:00"), h("10:00"))
achado("R2 isError via CallToolResult", resumo(r))
st, _, r = mcp_req(u, "tools/call", {"name": "explode", "arguments": {}}, "explode")
achado("R2 isError via ToolError", resumo(r))

# W02 livre
st, _, r = reservar(u, "sala-aquario", h("09:00"), h("10:00"), "Doc", rid=2)
achado("W02 igual?", r == wire("02")["response"]["body"])

# R5 capability: caminho livre e sem-alternativa com caps {}
st, _, r = reservar(u, "sala-porao", h("09:00"), h("10:00"), "Doc", caps={})
achado("R5 livre com caps {}", {"http": st, **resumo(r)})
st, _, r = reservar(u, "sala-delorean", h("09:00"), h("10:00"), caps={})
achado("R5 erro de validacao com caps {}", {"http": st, **resumo(r)})
reservar(u, "sala-mirante", h("11:00"), h("12:00"))
st, _, r = reservar(u, "sala-mirante", h("11:00"), h("12:00"), caps={})
achado("R5 sem alternativa com caps {}", {"http": st, **resumo(r)})

# W03 / W06
st, _, r = reservar(u, "sala-garagem", h("14:00"), h("15:00"), "Marty", rid=3)
w3 = wire("03")["response"]["body"]
achado("W03 igual exceto requestState e chave?", sem_volateis(r["result"]) == sem_volateis(w3["result"]) and r["id"] == 3)
achado("W03 chave emitida", next(iter(r["result"]["inputRequests"])))
achado("W03 requestState prefixo/tamanho", [r["result"]["requestState"][:3], len(r["result"]["requestState"])])
estado_w3 = r["result"]["requestState"]
chave_w3 = next(iter(r["result"]["inputRequests"]))
st, _, r6 = reservar(u, "sala-garagem", h("14:00"), h("15:00"), "Marty", caps={}, rid=6)
w6 = wire("06")["response"]
achado("W06 http/code/data", {"http": st, "code": r6["error"]["code"], "data": r6["error"].get("data"), "msg": r6["error"]["message"], "data_igual": r6["error"].get("data") == w6["body"]["error"]["data"]})

# R4 adulterado / ultimo caractere
for rot, adult in (("6 finais", estado_w3[:-6] + "AAAAAA"), ("ultimo char", estado_w3[:-1] + ("A" if estado_w3[-1] != "A" else "B"))):
    st, _, r = retomar(u, "sala-garagem", h("14:00"), h("15:00"), chave_w3, {"action": "accept", "content": {"sala": "sala-fusca"}}, adult, "Marty")
    achado(f"R4 adulterado ({rot})", {"http": st, **resumo(r)})

# R10 argumentos divergentes
st, _, r = retomar(u, "sala-mirante", h("13:00"), h("14:00"), chave_w3, {"action": "accept", "content": {"sala": "sala-fusca"}}, estado_w3, "Biff")
achado("R10 argumentos divergentes", {"http": st, **resumo(r)})

# FR-033: escolha invalida, content sem sala, sem a chave
st, _, r = retomar(u, "sala-garagem", h("14:00"), h("15:00"), chave_w3, {"action": "accept", "content": {"sala": "sala-aquario"}}, estado_w3, "Marty")
achado("R10/FR-033 sala nao oferecida", {"http": st, **resumo(r)})
st, _, r = retomar(u, "sala-garagem", h("14:00"), h("15:00"), chave_w3, {"action": "accept", "content": {}}, estado_w3, "Marty")
achado("R10/FR-033 content sem sala", {"http": st, **resumo(r)})
st, _, r = retomar(u, "sala-garagem", h("14:00"), h("15:00"), None, None, estado_w3, "Marty", respostas={"outra:chave": {"action": "accept", "content": {"sala": "sala-fusca"}}})
achado("R10/FR-033 inputResponses sem a chave emitida", {"http": st, **resumo(r)})

# W04 accept
st, _, r = retomar(u, "sala-garagem", h("14:00"), h("15:00"), chave_w3, {"action": "accept", "content": {"sala": "sala-fusca"}}, estado_w3, "Marty")
achado("W04 retry accept", resumo(r))
# mesmo estado de novo: sala-fusca agora ocupada por esta propria reserva
st, _, r = retomar(u, "sala-garagem", h("14:00"), h("15:00"), chave_w3, {"action": "accept", "content": {"sala": "sala-fusca"}}, estado_w3, "Marty")
achado("R10(b) selada: estado reapresentado, sala ofertada agora ocupada", {"http": st, **resumo(r)})

# W11 decline + cancel
st, _, r = reservar(u, "sala-fusca", h("16:00"), h("17:00"), "Jennifer")
est11, ch11 = r["result"]["requestState"], next(iter(r["result"]["inputRequests"]))
achado("conflito fusca 16h alternativas", resumo(r)["schema_sala"])
st, _, r = retomar(u, "sala-fusca", h("16:00"), h("17:00"), ch11, {"action": "decline"}, est11, "Jennifer")
w11 = wire("11")["response"]["body"]["result"]
achado("W11 decline igual?", r["result"] == w11)
st, _, r = retomar(u, "sala-fusca", h("16:00"), h("17:00"), ch11, {"action": "cancel"}, est11, "Jennifer")
achado("R3 cancel", resumo(r))
A.parar()

# ---------------------------------------------------------------- R10 (a) e (b): selada x ingenua
for variante in ("ingenua", "selada"):
    # (b) sala oferecida e ocupada antes do retry, mesmo processo
    m, e = montar(variante, CHAVE)
    S = Rodando(m)
    st, _, r = reservar(S.url, "sala-garagem", h("14:00"), h("15:00"), "Marty")
    es, ch = r["result"]["requestState"], next(iter(r["result"]["inputRequests"]))
    reservar(S.url, "sala-fusca", h("14:00"), h("15:00"), "Outro")  # ocupa a sala ofertada
    st, _, r = retomar(S.url, "sala-garagem", h("14:00"), h("15:00"), ch, {"action": "accept", "content": {"sala": "sala-fusca"}}, es, "Marty")
    achado(f"R10(b) {variante}: sala ofertada ocupada antes do retry", {"http": st, **resumo(r)})
    S.parar()

    # (a) conflito some no restart: pausa em A (conflito criado em memoria), retry em B (mesma chave)
    m1, e1 = montar(variante, CHAVE)
    P1 = Rodando(m1)
    reservar(P1.url, "sala-porao", h("10:00"), h("11:00"), "Ocupante")
    st, _, r = reservar(P1.url, "sala-porao", h("10:00"), h("11:00"), "Doc")
    es, ch = r["result"]["requestState"], next(iter(r["result"]["inputRequests"]))
    achado(f"R10(a) {variante}: alternativas na pausa", resumo(r)["schema_sala"])
    P1.parar()
    m2, e2 = montar(variante, CHAVE)
    P2 = Rodando(m2)
    st, _, r = retomar(P2.url, "sala-porao", h("10:00"), h("11:00"), ch, {"action": "accept", "content": {"sala": "sala-garagem"}}, es, "Doc")
    achado(f"R10(a)+R4 {variante}: retry apos restart, conflito sumiu", {"http": st, **resumo(r)})
    P2.parar()

# ---------------------------------------------------------------- R4: chave padrao (efemera) e expiracao
m1, _ = montar("selada", None)
P1 = Rodando(m1)
st, _, r = reservar(P1.url, "sala-garagem", h("14:00"), h("15:00"), "Marty")
es, ch = r["result"]["requestState"], next(iter(r["result"]["inputRequests"]))
P1.parar()
m2, _ = montar("selada", None)
P2 = Rodando(m2)
st, _, r = retomar(P2.url, "sala-garagem", h("14:00"), h("15:00"), ch, {"action": "accept", "content": {"sala": "sala-fusca"}}, es, "Marty")
achado("R4 chave padrao (efemera): retry apos restart", {"http": st, **resumo(r)})
P2.parar()

m3, _ = montar("selada", CHAVE, ttl=1.0)
P3 = Rodando(m3)
st, _, r = reservar(P3.url, "sala-garagem", h("14:00"), h("15:00"), "Marty")
es, ch = r["result"]["requestState"], next(iter(r["result"]["inputRequests"]))
time.sleep(1.5)
st, _, r = retomar(P3.url, "sala-garagem", h("14:00"), h("15:00"), ch, {"action": "accept", "content": {"sala": "sala-fusca"}}, es, "Marty")
achado("R4 expirado (ttl=1s, retry em 1.5s)", {"http": st, **resumo(r)})
P3.parar()

# ---------------------------------------------------------------- R7: middleware ASGI de log
linhas: list[str] = []


def com_log(app):  # type: ignore[no-untyped-def]
    async def wrapper(scope, receive, send):  # type: ignore[no-untyped-def]
        if scope["type"] != "http" or scope["method"] != "POST":
            await app(scope, receive, send)
            return
        partes = []
        while True:
            msg = await receive()
            partes.append(msg.get("body", b""))
            if not msg.get("more_body"):
                break
        corpo = b"".join(partes)
        try:
            d = json.loads(corpo)
            p = d.get("params") or {}
            linhas.append(
                f"method={d.get('method')} id={d.get('id')} name={p.get('name') or p.get('uri') or '-'} "
                f"traceparent={(p.get('_meta') or {}).get('traceparent', '-')} retry={'sim' if 'requestState' in p else 'nao'}"
            )
        except Exception:  # noqa: BLE001
            linhas.append("corpo nao JSON")
        entregue = False

        async def replay():  # type: ignore[no-untyped-def]
            nonlocal entregue
            if not entregue:
                entregue = True
                return {"type": "http.request", "body": corpo, "more_body": False}
            return await receive()

        await app(scope, replay, send)

    return wrapper


m, _ = montar("selada", CHAVE)
L = Rodando(m, wrap=com_log)
st1, _, r1 = mcp_req(L.url, "tools/list", {}, rid=77)
st2, _, r2 = mcp_req(L.url, "tools/call", {"name": "listar_salas", "arguments": {}}, "listar_salas", omitir="io.modelcontextprotocol/protocolVersion", rid=78)
st3, _, r3 = reservar(L.url, "sala-garagem", h("14:00"), h("15:00"), "Marty", rid=79)
retomar(L.url, "sala-garagem", h("14:00"), h("15:00"), next(iter(r3["result"]["inputRequests"])), {"action": "decline"}, r3["result"]["requestState"], "Marty")
achado("R7 corpo reinjetado funciona (tools/list 200, rejeitado 400)", [st1, st2])
for ln in linhas:
    achado("R7 linha", ln)
L.parar()
print("FIM")
