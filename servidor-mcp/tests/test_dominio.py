"""Regras puras de reserva: janela de uso, duração, sobreposição e ordem das alternativas."""

import pytest

from servidor_mcp.dominio import (
    Reserva,
    Sala,
    alternativas,
    conflitos,
    dentro_da_janela,
    duracao_ok,
    instante,
    sobrepoe,
)

DIA = "2026-11-03"


def h(hora: str, dia: str = DIA):
    """Instante no horário local da central (-03:00)."""
    return instante(f"{dia}T{hora}:00-03:00")


def sala(id_: str, capacidade: int) -> Sala:
    return Sala(id=id_, nome=id_, capacidade=capacidade, recursos=[])


def reserva(id_: str, sala_: str, inicio: str, fim: str) -> Reserva:
    return Reserva(
        id=id_,
        sala=sala_,
        inicio=f"{DIA}T{inicio}:00-03:00",
        fim=f"{DIA}T{fim}:00-03:00",
        responsavel="Teste",
    )


# Janela de uso


@pytest.mark.parametrize(
    ("inicio", "fim"),
    [("08:00", "09:00"), ("19:00", "20:00"), ("08:00", "20:00")],
)
def test_janela_aceita_extremos_exatos_de_abertura_e_fechamento(inicio, fim):
    assert dentro_da_janela(h(inicio), h(fim))


def test_janela_recusa_inicio_antes_da_abertura():
    assert not dentro_da_janela(h("07:59"), h("08:30"))


def test_janela_recusa_fim_depois_do_fechamento():
    assert not dentro_da_janela(h("19:30"), h("20:01"))


def test_janela_converte_utc_para_o_horario_local():
    # 11:00 em UTC são 08:00 em -03:00, exatamente a abertura.
    assert dentro_da_janela(instante(f"{DIA}T11:00:00Z"), h("09:00"))


def test_janela_recusa_utc_que_cai_antes_da_abertura_local():
    # 10:59 em UTC são 07:59 em -03:00.
    assert not dentro_da_janela(instante(f"{DIA}T10:59:00Z"), h("09:00"))


def test_janela_recusa_intervalo_que_atravessa_a_meia_noite():
    assert not dentro_da_janela(h("22:00"), h("00:00", dia="2026-11-04"))


# Duração


def test_duracao_de_duas_horas_exatas_e_aceita():
    assert duracao_ok(h("09:00"), h("11:00"))


def test_duracao_de_duas_horas_e_um_minuto_e_recusada():
    assert not duracao_ok(h("09:00"), h("11:01"))


# Sobreposição


def test_intervalos_encostados_nao_conflitam():
    assert not sobrepoe(h("14:00"), h("15:00"), h("15:00"), h("16:00"))
    assert not sobrepoe(h("15:00"), h("16:00"), h("14:00"), h("15:00"))


@pytest.mark.parametrize(
    ("inicio", "fim"),
    [("13:30", "14:30"), ("14:30", "15:30")],
)
def test_sobreposicao_parcial_conflita(inicio, fim):
    assert sobrepoe(h(inicio), h(fim), h("14:00"), h("15:00"))


def test_intervalo_contido_conflita_nos_dois_sentidos():
    assert sobrepoe(h("14:15"), h("14:45"), h("14:00"), h("15:00"))
    assert sobrepoe(h("14:00"), h("15:00"), h("14:15"), h("14:45"))


def test_intervalo_identico_conflita():
    assert sobrepoe(h("14:00"), h("15:00"), h("14:00"), h("15:00"))


def test_conflitos_considera_so_a_sala_pedida_e_ordena_por_inicio_e_id():
    reservas = [
        reserva("res-0009", "sala-a", "10:30", "11:30"),
        reserva("res-0004", "sala-b", "10:00", "11:00"),
        reserva("res-0007", "sala-a", "09:30", "10:30"),
        reserva("res-0003", "sala-a", "10:30", "11:00"),
        reserva("res-0002", "sala-a", "11:00", "12:00"),
    ]
    encontradas = conflitos(reservas, "sala-a", h("10:00"), h("11:00"))
    assert [r.id for r in encontradas] == ["res-0007", "res-0003", "res-0009"]


# Alternativas


def test_alternativas_ordenam_por_capacidade_e_depois_por_id():
    salas = [
        sala("sala-pedida", 6),
        sala("sala-zeta", 12),
        sala("sala-grande", 20),
        sala("sala-alfa", 12),
    ]
    assert alternativas(salas, [], "sala-pedida", h("10:00"), h("11:00")) == [
        "sala-alfa",
        "sala-zeta",
        "sala-grande",
    ]


def test_alternativas_excluem_a_pedida_as_ocupadas_e_as_menores():
    salas = [
        sala("sala-menor", 4),
        sala("sala-pedida", 12),
        sala("sala-ocupada", 12),
        sala("sala-livre", 12),
        sala("sala-maior", 20),
    ]
    reservas = [
        reserva("res-0001", "sala-pedida", "14:00", "15:00"),
        reserva("res-0002", "sala-ocupada", "14:30", "15:30"),
    ]
    assert alternativas(salas, reservas, "sala-pedida", h("14:00"), h("15:00")) == [
        "sala-livre",
        "sala-maior",
    ]


def test_alternativas_aceitam_sala_ocupada_so_fora_do_intervalo():
    salas = [sala("sala-pedida", 6), sala("sala-vizinha", 6)]
    reservas = [reserva("res-0001", "sala-vizinha", "15:00", "16:00")]
    assert alternativas(salas, reservas, "sala-pedida", h("14:00"), h("15:00")) == ["sala-vizinha"]


def test_alternativas_sao_cortadas_em_tres():
    salas = [sala("sala-pedida", 4)] + [sala(f"sala-{letra}", 8) for letra in "edcba"]
    assert alternativas(salas, [], "sala-pedida", h("10:00"), h("11:00")) == [
        "sala-a",
        "sala-b",
        "sala-c",
    ]


def test_sem_candidata_nao_ha_alternativas():
    salas = [sala("sala-pedida", 20), sala("sala-pequena", 12)]
    assert alternativas(salas, [], "sala-pedida", h("10:00"), h("11:00")) == []
