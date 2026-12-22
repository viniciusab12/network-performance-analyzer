"""Testes da lista de sessões usada pelo dashboard (dados fictícios)."""

from datetime import datetime, timedelta, timezone

import pandas as pd
import pytest

from npa.analysis.dados import listar_sessoes
from npa.collectors.ping_parser import Status, Tentativa
from npa.config import Configuracao, Destino
from npa.storage.banco import (
    conectar,
    encerrar_sessao,
    gravar_tentativa,
    iniciar_sessao,
    registrar_destino,
)

GATEWAY = Destino("Gateway", "192.168.2.1", "gateway")
CONFIG = Configuracao(1.0, 1000, None, (GATEWAY,))
INICIO = datetime(2026, 12, 22, 20, 0, tzinfo=timezone.utc)


@pytest.fixture
def banco(tmp_path):
    """Sessão 1 com 3 tentativas e encerrada após 30 min; sessão 2 sem tentativas e sem fim."""
    conexao = conectar(tmp_path / "teste.db")
    destino = registrar_destino(conexao, GATEWAY)
    s1 = iniciar_sessao(conexao, INICIO, CONFIG, "Wi-Fi", "primeira")
    for seq in (1, 2, 3):
        horario = INICIO + timedelta(seconds=seq - 1)
        gravar_tentativa(conexao, s1, destino, horario, seq, Tentativa(Status.RESPOSTA, 2.0, 64))
    encerrar_sessao(conexao, s1, INICIO + timedelta(minutes=30))
    iniciar_sessao(conexao, INICIO + timedelta(hours=1), CONFIG, "Cabo", "segunda")
    yield conexao
    conexao.close()


def test_lista_da_mais_recente_para_a_mais_antiga(banco):
    assert list(listar_sessoes(banco)["sessao_id"]) == [2, 1]


def test_conta_tentativas_inclusive_zero(banco):
    sessoes = listar_sessoes(banco).set_index("sessao_id")
    assert sessoes.loc[1, "tentativas"] == 3
    assert sessoes.loc[2, "tentativas"] == 0


def test_duracao_em_minutos_e_vazia_sem_fim(banco):
    sessoes = listar_sessoes(banco).set_index("sessao_id")
    assert sessoes.loc[1, "duracao_min"] == pytest.approx(30.0)
    assert pd.isna(sessoes.loc[2, "duracao_min"])