"""Catálogo de salas, reservas e política de uso, carregado em memória a partir de dados/.

Também concentra as regras de reserva: janela de uso, duração máxima, sobreposição de intervalos
e escolha de alternativas. São funções puras sobre listas, sem dependência do protocolo.
"""

import json
import re
from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone
from pathlib import Path

from .mensagens import (
    DATA_INVALIDA,
    DURACAO_ACIMA,
    FORA_DA_JANELA,
    INTERVALO_INVALIDO,
    SALA_INEXISTENTE,
)

DIR_DADOS = Path(__file__).resolve().parents[2] / "dados"

# A política de uso é expressa no horário local da central.
FUSO = timezone(timedelta(hours=-3))
ABERTURA = time(8, 0, 0)
FECHAMENTO = time(20, 0, 0)
DURACAO_MAXIMA = timedelta(hours=2)
MAXIMO_ALTERNATIVAS = 3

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

    def criar_reserva(self, sala: str, inicio: str, fim: str, responsavel: str) -> Reserva:
        """Gera o próximo id sequencial e guarda a reserva com os textos como recebidos.

        É a única operação que muda o estado do processo.
        """
        reserva = Reserva(
            id=f"res-{self.proximo_numero:04d}",
            sala=sala,
            inicio=inicio,
            fim=fim,
            responsavel=responsavel,
        )
        self.proximo_numero += 1
        self.reservas.append(reserva)
        return reserva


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


def instante(texto: str) -> datetime | None:
    """Converte um texto ISO 8601 com fuso. Devolve None se o texto for inválido ou não tiver fuso."""
    # fromisoformat só passa a aceitar o sufixo "Z" no Python 3.11.
    if texto.endswith("Z"):
        texto = texto[:-1] + "+00:00"
    try:
        valor = datetime.fromisoformat(texto)
    except ValueError:
        return None
    # Sem fuso (ou só a data) não há como situar o instante na janela de uso.
    if valor.tzinfo is None:
        return None
    return valor


def _no_horario(valor: datetime) -> bool:
    return ABERTURA <= valor.astimezone(FUSO).time() <= FECHAMENTO


def dentro_da_janela(inicio: datetime, fim: datetime) -> bool:
    """Cada extremo, no horário local, fica entre a abertura e o fechamento, inclusive."""
    return _no_horario(inicio) and _no_horario(fim)


def duracao_ok(inicio: datetime, fim: datetime) -> bool:
    return fim - inicio <= DURACAO_MAXIMA


def sobrepoe(inicio1: datetime, fim1: datetime, inicio2: datetime, fim2: datetime) -> bool:
    """Intervalos semiabertos: um que termina quando o outro começa não conflita."""
    return inicio1 < fim2 and inicio2 < fim1


def _periodo(reserva: Reserva) -> tuple[datetime, datetime]:
    # As reservas guardadas sempre têm instantes válidos: as de dados/ são fixas e as criadas
    # passaram por validar_pedido.
    return instante(reserva.inicio), instante(reserva.fim)


def conflitos(reservas: list[Reserva], sala: str, inicio: datetime, fim: datetime) -> list[Reserva]:
    """Reservas da sala que se sobrepõem a [inicio, fim), em ordem de início e depois de id."""
    encontradas = [r for r in reservas if r.sala == sala and sobrepoe(*_periodo(r), inicio, fim)]
    return sorted(encontradas, key=lambda r: (_periodo(r)[0], r.id))


def alternativas(
    salas: list[Sala], reservas: list[Reserva], sala: str, inicio: datetime, fim: datetime
) -> list[str]:
    """Salas livres no intervalo e no mínimo tão grandes quanto a pedida, menores primeiro."""
    capacidade = next(s.capacidade for s in salas if s.id == sala)
    candidatas = [
        s
        for s in salas
        if s.id != sala
        and s.capacidade >= capacidade
        and not conflitos(reservas, s.id, inicio, fim)
    ]
    candidatas.sort(key=lambda s: (s.capacidade, s.id))
    return [s.id for s in candidatas[:MAXIMO_ALTERNATIVAS]]


def validar_pedido(estado: Estado, sala: str, inicio: str, fim: str) -> str | tuple[datetime, datetime]:
    """Aplica as regras do pedido em ordem fixa.

    Devolve a mensagem da primeira regra violada, ou o intervalo já convertido em instantes.
    """
    if not any(s.id == sala for s in estado.salas):
        return SALA_INEXISTENTE.format(sala)
    a = instante(inicio)
    b = instante(fim)
    if a is None or b is None:
        return DATA_INVALIDA
    if b <= a:
        return INTERVALO_INVALIDO
    if not dentro_da_janela(a, b):
        return FORA_DA_JANELA
    if not duracao_ok(a, b):
        return DURACAO_ACIMA
    return a, b
