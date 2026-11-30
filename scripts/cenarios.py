"""Ferramenta de ensaio manual contra o servidor MCP. Só biblioteca padrão.

Envia os requests como o validador: `_meta` completo e os headers MCP-Protocol-Version,
Mcp-Method e Mcp-Name, com um id novo por request. Imprime o status HTTP e o corpo JSON.

Uso:
    python3 scripts/cenarios.py [--url URL] consultar <sala> <inicio> <fim>
    python3 scripts/cenarios.py [--url URL] reservar <sala> <inicio> <fim> <resp> [--sem-caps]
    python3 scripts/cenarios.py [--url URL] retry <n> <sala|decline|cancel|vazio> [--chave CHAVE]
    python3 scripts/cenarios.py [--url URL] retry-adulterado <n> <sala> [--posicao inicio|meio|fim]
    python3 scripts/cenarios.py limpar
    python3 scripts/cenarios.py [--url URL] replay [NN ...]

Um horario hh:mm vira 2026-11-03Thh:mm:00-03:00. Um valor que contem T vai como esta.

Uma pausa (input_required) e gravada em <tmp>/central-de-salas-pausas/pausa-<n>.json, no diretorio
temporario do sistema, com os argumentos, a chave do
inputRequests e o requestState, e o numero n e impresso. O retry reusa esses tres valores sem
alteracao. `limpar` apaga as pausas, e a numeracao volta a 1.

O replay sem argumentos roda a sequencia completa dos exemplos de wire, contra um servidor
recem-iniciado. Com argumentos, reenvia so os exemplos sem requestState (01, 02, 05).
"""

import argparse
import copy
import json
import secrets
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

URL_PADRAO = "http://127.0.0.1:7301/mcp"
PROTOCOLO = "2026-07-28"
CAPS_PADRAO = {"elicitation": {"form": {}}}
DIA = "2026-11-03"
DIR_REPO = Path(__file__).resolve().parents[1]
DIR_WIRE = DIR_REPO / "exemplos" / "wire"
# As pausas gravadas ficam fora do repositorio.
DIR_PAUSAS = Path(tempfile.gettempdir()) / "central-de-salas-pausas"
REPLAY_SIMPLES = ("01", "02", "05")
BASE64URL = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"


def horario(valor: str) -> str:
    if "T" in valor:
        return valor
    return f"{DIA}T{valor}:00-03:00"


# --- transporte ---------------------------------------------------------------------------

def post(url: str, corpo: dict, cabecalhos: dict) -> tuple[int, dict]:
    req = urllib.request.Request(url, data=json.dumps(corpo).encode(), headers=cabecalhos, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            status, bruto = r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        status, bruto = e.code, e.read().decode()
    except urllib.error.URLError as e:
        raise SystemExit(f"sem conexao com {url}: {e}")
    try:
        return status, json.loads(bruto)
    except json.JSONDecodeError:
        return status, {"_bruto": bruto}


def enviar(url: str, metodo: str, params: dict, nome: str | None = None,
           capabilities: dict | None = None) -> tuple[int, dict]:
    meta = {
        "io.modelcontextprotocol/protocolVersion": PROTOCOLO,
        "io.modelcontextprotocol/clientCapabilities": CAPS_PADRAO if capabilities is None else capabilities,
    }
    cabecalhos = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "MCP-Protocol-Version": PROTOCOLO,
        "Mcp-Method": metodo,
    }
    if nome:
        cabecalhos["Mcp-Name"] = nome
    corpo = {"jsonrpc": "2.0", "id": secrets.token_hex(6), "method": metodo,
             "params": {**params, "_meta": meta}}
    return post(url, corpo, cabecalhos)


def imprimir(status: int, corpo: dict) -> None:
    print(f"HTTP {status}")
    print(json.dumps(corpo, indent=2, ensure_ascii=False))


def chamar_tool(url: str, nome: str, argumentos: dict, **kw) -> tuple[int, dict]:
    return enviar(url, "tools/call", {"name": nome, "arguments": argumentos}, nome, **kw)


# --- pausas gravadas ------------------------------------------------------------------------

def arquivos_de_pausa() -> list[Path]:
    return sorted(DIR_PAUSAS.glob("pausa-*.json"), key=lambda p: int(p.stem.split("-")[1]))


def pausa_de(corpo: dict) -> tuple[str, str] | None:
    """(chave, requestState) se a resposta e uma pausa, senao None."""
    resultado = corpo.get("result")
    if not isinstance(resultado, dict) or resultado.get("resultType") != "input_required":
        return None
    chaves = list(resultado.get("inputRequests") or {})
    if len(chaves) != 1 or not isinstance(resultado.get("requestState"), str):
        raise SystemExit(f"pausa sem uma chave unica ou sem requestState: {chaves}")
    return chaves[0], resultado["requestState"]


def gravar_pausa(argumentos: dict, chave: str, estado: str) -> int:
    existentes = arquivos_de_pausa()
    numero = int(existentes[-1].stem.split("-")[1]) + 1 if existentes else 1
    DIR_PAUSAS.mkdir(parents=True, exist_ok=True)
    destino = DIR_PAUSAS / f"pausa-{numero}.json"
    destino.write_text(
        json.dumps({"argumentos": argumentos, "chave": chave, "requestState": estado}, indent=2),
        encoding="utf-8",
    )
    return numero


def ler_pausa(numero: int) -> dict:
    caminho = DIR_PAUSAS / f"pausa-{numero}.json"
    if not caminho.exists():
        raise SystemExit(f"pausa {numero} nao existe em {DIR_PAUSAS}")
    return json.loads(caminho.read_text(encoding="utf-8"))


def resposta_de(escolha: str) -> dict:
    if escolha in ("decline", "cancel"):
        return {"action": escolha}
    if escolha == "vazio":
        return {"action": "accept", "content": {}}
    return {"action": "accept", "content": {"sala": escolha}}


def registrar_se_pausou(argumentos: dict, corpo: dict) -> None:
    achada = pausa_de(corpo)
    if achada is not None:
        print(f"pausa {gravar_pausa(argumentos, *achada)}")


def adulterar(estado: str, posicao: str) -> tuple[str, int]:
    # O inicio e o primeiro caractere depois do prefixo de versao ("v1."), para mexer no
    # conteudo selado e nao no rotulo.
    inicio = estado.index(".") + 1 if "." in estado else 0
    indice = {"inicio": inicio, "meio": (inicio + len(estado)) // 2, "fim": len(estado) - 1}[posicao]
    while estado[indice] not in BASE64URL:
        indice += 1
    trocado = BASE64URL[(BASE64URL.index(estado[indice]) + 1) % len(BASE64URL)]
    return estado[:indice] + trocado + estado[indice + 1:], indice


# --- subcomandos ----------------------------------------------------------------------------

def cmd_consultar(args) -> None:
    argumentos = {"sala": args.sala, "inicio": horario(args.inicio), "fim": horario(args.fim)}
    imprimir(*chamar_tool(args.url, "consultar_disponibilidade", argumentos))


def cmd_reservar(args) -> None:
    argumentos = {"sala": args.sala, "inicio": horario(args.inicio), "fim": horario(args.fim),
                  "responsavel": args.responsavel}
    status, corpo = chamar_tool(args.url, "reservar_sala", argumentos,
                                capabilities={} if args.sem_caps else None)
    imprimir(status, corpo)
    registrar_se_pausou(argumentos, corpo)


def _retry(url: str, pausa: dict, resposta: dict, chave: str, estado: str) -> tuple[int, dict]:
    params = {"name": "reservar_sala", "arguments": pausa["argumentos"],
              "inputResponses": {chave: resposta}, "requestState": estado}
    return enviar(url, "tools/call", params, "reservar_sala")


def cmd_retry(args) -> None:
    pausa = ler_pausa(args.numero)
    status, corpo = _retry(args.url, pausa, resposta_de(args.escolha),
                           args.chave or pausa["chave"], pausa["requestState"])
    imprimir(status, corpo)
    registrar_se_pausou(pausa["argumentos"], corpo)


def cmd_retry_adulterado(args) -> None:
    pausa = ler_pausa(args.numero)
    estado, indice = adulterar(pausa["requestState"], args.posicao)
    print(f"requestState com o caractere {indice} trocado ({args.posicao}, de {len(estado)})")
    imprimir(*_retry(args.url, pausa, resposta_de(args.sala), pausa["chave"], estado))


def cmd_limpar(args) -> None:
    arquivos = arquivos_de_pausa()
    for caminho in arquivos:
        caminho.unlink()
    print(f"{len(arquivos)} pausa(s) apagada(s)")


# --- replay ---------------------------------------------------------------------------------

def divergencias(esperado, recebido, caminho: str = "$") -> list[str]:
    """Caminhos em que dois valores JSON diferem. Listas comparam posicao a posicao."""
    if isinstance(esperado, dict) and isinstance(recebido, dict):
        saida = []
        for chave in list(esperado) + [k for k in recebido if k not in esperado]:
            filho = f"{caminho}.{chave}"
            if chave not in recebido:
                saida.append(f"{filho}: falta no recebido")
            elif chave not in esperado:
                saida.append(f"{filho}: sobra no recebido")
            else:
                saida.extend(divergencias(esperado[chave], recebido[chave], filho))
        return saida
    if isinstance(esperado, list) and isinstance(recebido, list):
        saida = []
        if len(esperado) != len(recebido):
            saida.append(f"{caminho}: {len(esperado)} itens esperados, {len(recebido)} recebidos")
        for i, (e, r) in enumerate(zip(esperado, recebido)):
            saida.extend(divergencias(e, r, f"{caminho}[{i}]"))
        return saida
    # bool e int nao se confundem: True == 1 em Python, mas nao em JSON.
    if type(esperado) is not type(recebido) or esperado != recebido:
        return [f"{caminho}: esperado {json.dumps(esperado, ensure_ascii=False)[:200]}"
                f", recebido {json.dumps(recebido, ensure_ascii=False)[:200]}"]
    return []


def exemplo(numero: str) -> tuple[str, dict]:
    achados = sorted(DIR_WIRE.glob(f"{numero}-*.json"))
    if len(achados) != 1:
        raise SystemExit(f"exemplo {numero}: esperado um arquivo em {DIR_WIRE}, achei {len(achados)}")
    return achados[0].name, json.loads(achados[0].read_text(encoding="utf-8"))


def relatar(rotulo: str, diffs: list[str]) -> bool:
    if diffs:
        print(f"{rotulo}: diverge")
        for d in diffs:
            print(f"  {d}")
        return False
    print(f"{rotulo}: igual")
    return True


def comparar_inteiro(dados: dict, status: int, corpo: dict) -> list[str]:
    return divergencias(
        {"httpStatus": dados["response"]["httpStatus"], "body": dados["response"]["body"]},
        {"httpStatus": status, "body": corpo},
    )


def com_estado(corpo: dict, chave: str, estado: str) -> dict:
    """O corpo de um retry do exemplo, com a chave e o requestState reais desta execucao."""
    novo = copy.deepcopy(corpo)
    params = novo["params"]
    (resposta,) = params["inputResponses"].values()
    params["inputResponses"] = {chave: resposta}
    params["requestState"] = estado
    return novo


def sem_retry(corpo: dict, id_novo: int) -> dict:
    """O pedido original de um retry do exemplo: mesmos argumentos, sem resposta nem estado."""
    novo = copy.deepcopy(corpo)
    novo["id"] = id_novo
    novo["params"].pop("inputResponses")
    novo["params"].pop("requestState")
    return novo


def replay_completo(url: str) -> bool:
    ok = True
    for numero in ("01", "02"):
        nome, dados = exemplo(numero)
        ok &= relatar(nome, comparar_inteiro(dados, *post(url, dados["request"]["body"], dados["request"]["headers"])))

    # exemplo 03: o requestState muda a cada execucao (nonce) e a chave depende do modulo do resolver.
    nome, w03 = exemplo("03")
    status, corpo = post(url, w03["request"]["body"], w03["request"]["headers"])
    achada = pausa_de(corpo)
    if achada is None:
        relatar(nome, comparar_inteiro(w03, status, corpo))
        print("  sem pausa: o exemplo 04 nao pode rodar")
        return False
    chave, estado = achada
    esperado = copy.deepcopy(w03)
    resultado = esperado["response"]["body"]["result"]
    (pergunta,) = resultado["inputRequests"].values()
    resultado["inputRequests"] = {chave: pergunta}
    resultado["requestState"] = estado
    ok &= relatar(f"{nome} (sem requestState, chave {chave})", comparar_inteiro(esperado, status, corpo))

    nome, w04 = exemplo("04")
    status, corpo = post(url, com_estado(w04["request"]["body"], chave, estado), w04["request"]["headers"])
    ok &= relatar(f"{nome} (chave e requestState do 03)", comparar_inteiro(w04, status, corpo))

    nome, dados = exemplo("05")
    ok &= relatar(nome, comparar_inteiro(dados, *post(url, dados["request"]["body"], dados["request"]["headers"])))

    nome, w11 = exemplo("11")
    status, corpo = post(url, sem_retry(w11["request"]["body"], 11), w11["request"]["headers"])
    achada = pausa_de(corpo)
    if achada is None:
        print(f"pausa para {nome}: nao veio input_required (HTTP {status})")
        print(f"  {json.dumps(corpo, ensure_ascii=False)[:300]}")
        return False
    print(f"pausa para {nome}: input_required, chave {achada[0]}")
    status, corpo = post(url, com_estado(w11["request"]["body"], *achada), w11["request"]["headers"])
    ok &= relatar(f"{nome} (chave e requestState da pausa)", comparar_inteiro(w11, status, corpo))

    # exemplo 06: a mensagem cita a chave do resolver, que varia; o contrato fixa codigo, status e data.
    nome, w06 = exemplo("06")
    status, corpo = post(url, w06["request"]["body"], w06["request"]["headers"])
    erro_esperado = w06["response"]["body"]["error"]
    erro = corpo.get("error") or {}
    ok &= relatar(f"{nome} (codigo, HTTP e data)", divergencias(
        {"httpStatus": w06["response"]["httpStatus"], "code": erro_esperado["code"], "data": erro_esperado["data"]},
        {"httpStatus": status, "code": erro.get("code"), "data": erro.get("data")},
    ))
    return ok


def cmd_replay(args) -> int:
    if not args.numeros:
        return 0 if replay_completo(args.url) else 1
    fora = [n for n in args.numeros if n not in REPLAY_SIMPLES]
    if fora:
        raise SystemExit(f"replay com numeros aceita so {', '.join(REPLAY_SIMPLES)}; recebi {', '.join(fora)}")
    ok = True
    for numero in args.numeros:
        nome, dados = exemplo(numero)
        ok &= relatar(nome, comparar_inteiro(dados, *post(args.url, dados["request"]["body"], dados["request"]["headers"])))
    return 0 if ok else 1


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", default=URL_PADRAO)
    sub = parser.add_subparsers(dest="comando", required=True)

    p = sub.add_parser("consultar", help="consultar_disponibilidade")
    p.add_argument("sala")
    p.add_argument("inicio")
    p.add_argument("fim")
    p.set_defaults(func=cmd_consultar)

    p = sub.add_parser("reservar", help="reservar_sala; grava a pausa, se vier")
    p.add_argument("sala")
    p.add_argument("inicio")
    p.add_argument("fim")
    p.add_argument("responsavel")
    p.add_argument("--sem-caps", action="store_true", help="clientCapabilities vazio")
    p.set_defaults(func=cmd_reservar)

    p = sub.add_parser("retry", help="refaz o pedido de uma pausa gravada")
    p.add_argument("numero", type=int)
    p.add_argument("escolha", help="sala, decline, cancel ou vazio")
    p.add_argument("--chave", help="troca a chave de inputResponses")
    p.set_defaults(func=cmd_retry)

    p = sub.add_parser("retry-adulterado", help="retry com um caractere do requestState trocado")
    p.add_argument("numero", type=int)
    p.add_argument("sala")
    p.add_argument("--posicao", choices=("inicio", "meio", "fim"), default="fim")
    p.set_defaults(func=cmd_retry_adulterado)

    p = sub.add_parser("limpar", help="apaga as pausas gravadas")
    p.set_defaults(func=cmd_limpar)

    p = sub.add_parser("replay", help="reenvia exemplos de wire e compara a resposta")
    p.add_argument("numeros", nargs="*", metavar="NN")
    p.set_defaults(func=cmd_replay)

    args = parser.parse_args()
    return args.func(args) or 0


if __name__ == "__main__":
    sys.exit(main())
