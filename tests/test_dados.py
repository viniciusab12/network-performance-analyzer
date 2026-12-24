"""Testes da carga das tentativas em DataFrame."""

from datetime import datetime, timedelta, timezone

import pandas as pd
import pytest

from npa.analysis.dados import carregar_tentativas
from npa.collectors.ping_parser import Status, Tentativa
from npa.config import Configuracao, Destino
from npa.storage.banco import conectar, gravar_tentativa, iniciar_sessao, registrar_destino

GATEWAY = Destino("Gateway", "192.168.2.1", "gateway")
GOOGLE = Destino("Google DNS", "8.8.8.8", "externo")
CONFIG = Configuracao(1.0, 1000, None, (GATEWAY, GOOGLE))
INICIO = datetime(2026, 12, 22, 20, 0, tzinfo=timezone.utc)


@pytest.fixture
def banco(tmp_path):
    """Banco com duas sessões. Os valores são fictícios, escolhidos para o teste."""
    conexao = conectar(tmp_path / "teste.db")
    gw, gg = registrar_destino(conexao, GATEWAY), registrar_destino(conexao, GOOGLE)
    s1 = iniciar_sessao(conexao, INICIO, CONFIG, "Wi-Fi")
    gravar_tentativa(conexao, s1, gw, INICIO, 1, Tentativa(Status.RESPOSTA, 2.0, 64))
    gravar_tentativa(conexao, s1, gg, INICIO, 1, Tentativa(Status.RESPOSTA, 23.0, 103))
    gravar_tentativa(conexao, s1, gw, INICIO + timedelta(seconds=1), 2, Tentativa(Status.RESPOSTA, 0.5, 64, True))
    gravar_tentativa(conexao, s1, gg, INICIO + timedelta(seconds=1), 2, Tentativa(Status.TEMPO_ESGOTADO))
    s2 = iniciar_sessao(conexao, INICIO + timedelta(hours=1), CONFIG, "Wi-Fi")
    gravar_tentativa(conexao, s2, gw, INICIO + timedelta(hours=1), 1, Tentativa(Status.RESPOSTA, 3.0, 64))
    yield conexao
    conexao.close()


def test_carrega_todas_as_tentativas_com_o_nome_do_destino(banco):
    tabela = carregar_tentativas(banco)
    assert len(tabela) == 5
    assert set(tabela["destino"]) == {"Gateway", "Google DNS"}
    assert list(tabela.columns) == [
        "sessao_id", "destino", "papel", "horario_utc", "seq",
        "status", "rtt_ms", "abaixo_resolucao", "sucesso",
    ]


def test_filtra_por_sessao(banco):
    assert len(carregar_tentativas(banco, sessao_id=1)) == 4
    assert len(carregar_tentativas(banco, sessao_id=2)) == 1


def test_horario_vira_data_em_utc(banco):
    horarios = carregar_tentativas(banco)["horario_utc"]
    assert str(horarios.dt.tz) == "UTC"
    assert horarios.iloc[0] == pd.Timestamp("2026-12-22 20:00:00", tz="UTC")


def test_perda_fica_sem_rtt_e_sem_sucesso(banco):
    tabela = carregar_tentativas(banco, sessao_id=1)
    perda = tabela[tabela["status"] == "tempo_esgotado"].iloc[0]
    assert pd.isna(perda["rtt_ms"])
    assert not perda["sucesso"]
    assert tabela["sucesso"].sum() == 3


def test_marcacao_abaixo_da_resolucao_vira_booleano(banco):
    tabela = carregar_tentativas(banco, sessao_id=1)
    assert tabela["abaixo_resolucao"].dtype == bool
    assert tabela["abaixo_resolucao"].sum() == 1


def test_gateway_vem_primeiro_mesmo_cadastrado_depois(tmp_path):
    # Situação da viagem: o novo gateway foi cadastrado depois dos destinos externos.
    conexao = conectar(tmp_path / "ordem.db")
    externo = registrar_destino(conexao, GOOGLE)
    gateway = registrar_destino(conexao, Destino("Gateway viagem", "192.168.100.1", "gateway"))
    sessao = iniciar_sessao(conexao, INICIO, CONFIG, "Wi-Fi")
    gravar_tentativa(conexao, sessao, externo, INICIO, 1, Tentativa(Status.RESPOSTA, 5.0, 120))
    gravar_tentativa(conexao, sessao, gateway, INICIO, 1, Tentativa(Status.RESPOSTA, 1.0, 64))
    assert list(carregar_tentativas(conexao, sessao)["destino"]) == ["Gateway viagem", "Google DNS"]
    conexao.close()
