"""W3C Trace Context: leitura do header traceparent e geração dos ids enviados ao servidor MCP.

Um header inválido conta como ausente. O que sai é sempre a versão 00, só com o bit sampled nas
flags. O tracestate não é lido.
"""

import re
import secrets
from dataclasses import dataclass

_CAMPOS = re.compile(r"([0-9a-f]{2})-([0-9a-f]{32})-([0-9a-f]{16})-([0-9a-f]{2})")
_TAMANHO_V00 = 55
_TRACE_ZERADO = "0" * 32
_SPAN_ZERADO = "0" * 16
_SAMPLED = 0x01


@dataclass(frozen=True)
class Trace:
    trace_id: str
    flags: str


def _campos(valores: list[str]) -> tuple[str, str, str, str] | None:
    # Mais de um header não tem regra no W3C; nenhum deles é escolhido.
    if len(valores) != 1:
        return None
    valor = valores[0].strip()
    casou = _CAMPOS.match(valor)
    if casou is None:
        return None
    versao, trace_id, span_id, flags = casou.groups()
    if versao == "ff" or trace_id == _TRACE_ZERADO or span_id == _SPAN_ZERADO:
        return None
    if versao == "00":
        if len(valor) != _TAMANHO_V00:
            return None
    elif len(valor) > _TAMANHO_V00 and valor[_TAMANHO_V00] != "-":
        return None
    return versao, trace_id, span_id, flags


def ler_traceparent(valores: list[str]) -> Trace | None:
    """O trace do header, ou None quando ele está ausente ou é inválido."""
    campos = _campos(valores)
    if campos is None:
        return None
    _, trace_id, _, flags = campos
    return Trace(trace_id, f"{int(flags, 16) & _SAMPLED:02x}")


def span_recebido(valores: list[str]) -> str | None:
    """O parent-id do header, só quando o header é aceito."""
    campos = _campos(valores)
    if campos is None:
        return None
    return campos[2]


def novo_trace() -> Trace:
    trace_id = secrets.token_hex(16)
    while trace_id == _TRACE_ZERADO:
        trace_id = secrets.token_hex(16)
    return Trace(trace_id, "01")


def traceparent(trace: Trace, proibido: str | None) -> str:
    """Um traceparent com span novo, nunca zerado e nunca igual ao span recebido."""
    span = secrets.token_hex(8)
    while span == _SPAN_ZERADO or span == proibido:
        span = secrets.token_hex(8)
    return f"00-{trace.trace_id}-{span}-{trace.flags}"
