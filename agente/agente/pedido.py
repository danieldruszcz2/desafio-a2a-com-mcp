"""Gramática do pedido de reserva e da resposta à pausa.

Só separa os campos do texto. Sala, data, janela, duração e sobreposição são decididas pelo servidor
MCP, e a escolha é comparada com as alternativas pela ponte, contra a pendência da Task.
"""

import re
from dataclasses import dataclass

_PEDIDO = re.compile(r"reservar +sala=(\S+) +inicio=(\S+) +fim=(\S+) +responsavel=(.+)")
_RESPOSTA = re.compile(r"escolha=(\S+)")
_RECUSA = "recusar"


@dataclass(frozen=True)
class Pedido:
    sala: str
    inicio: str
    fim: str
    responsavel: str

    def argumentos(self) -> dict[str, str]:
        """Os argumentos do tools/call, sem alteração e nesta ordem."""
        return {
            "sala": self.sala,
            "inicio": self.inicio,
            "fim": self.fim,
            "responsavel": self.responsavel,
        }


@dataclass(frozen=True)
class Escolha:
    sala: str


@dataclass(frozen=True)
class Recusa:
    pass


def texto_unico(mensagem: dict) -> str | None:
    """O texto da única part com `text`, sem os espaços das pontas.

    Parts sem `text` (raw, url, data) não contam. Nenhuma ou mais de uma part de texto dá None.
    """
    partes = mensagem.get("parts")
    if not isinstance(partes, list):
        return None
    textos = [p["text"] for p in partes if isinstance(p, dict) and isinstance(p.get("text"), str)]
    if len(textos) != 1:
        return None
    return textos[0].strip()


def ler_pedido(texto: str) -> Pedido | None:
    casou = _PEDIDO.fullmatch(texto)
    if casou is None:
        return None
    return Pedido(*casou.groups())


def ler_resposta(texto: str) -> Escolha | Recusa | None:
    casou = _RESPOSTA.fullmatch(texto)
    if casou is None:
        return None
    valor = casou.group(1)
    if valor == _RECUSA:
        return Recusa()
    return Escolha(valor)
