"""Catálogo de salas, reservas e política de uso, carregado em memória a partir de dados/."""

import json
import re
from dataclasses import dataclass
from pathlib import Path

DIR_DADOS = Path(__file__).resolve().parents[2] / "dados"

_ID_RESERVA = re.compile(r"res-(\d+)")


@dataclass(frozen=True)
class Sala:
    id: str
    nome: str
    capacidade: int
    recursos: list[str]


@dataclass
class Reserva:
    id: str
    sala: str
    # Texto como recebido; nunca é reescrito. Comparações usam o instante convertido.
    inicio: str
    fim: str
    responsavel: str


@dataclass
class Politica:
    texto: str
    versao: str


@dataclass
class Estado:
    salas: list[Sala]
    reservas: list[Reserva]
    politica: Politica
    proximo_numero: int


def _ler(diretorio: Path, nome: str) -> str:
    # read_text usa newline universal: um checkout com CRLF chega aqui com "\n".
    return (diretorio / nome).read_text(encoding="utf-8")


def _versao(texto: str) -> str:
    primeira = texto.split("\n", 1)[0]
    _, _, valor = primeira.partition("versao:")
    return valor.strip()


def _proximo_numero(reservas: list[Reserva]) -> int:
    numeros = [int(m.group(1)) for r in reservas if (m := _ID_RESERVA.fullmatch(r.id))]
    return max(numeros, default=0) + 1


def carregar(diretorio: Path) -> Estado:
    salas = [
        Sala(id=s["id"], nome=s["nome"], capacidade=s["capacidade"], recursos=list(s["recursos"]))
        for s in json.loads(_ler(diretorio, "salas.json"))
    ]
    reservas = [
        Reserva(id=r["id"], sala=r["sala"], inicio=r["inicio"], fim=r["fim"], responsavel=r["responsavel"])
        for r in json.loads(_ler(diretorio, "reservas.json"))
    ]
    texto = _ler(diretorio, "politica-de-uso.md")
    return Estado(
        salas=salas,
        reservas=reservas,
        politica=Politica(texto=texto, versao=_versao(texto)),
        proximo_numero=_proximo_numero(reservas),
    )
