"""Testes do resumo por destino e do relatório de sessão (dados fictícios)."""

from datetime import datetime, timedelta, timezone

import pytest

from npa.analysis.dados import carregar_tentativas
from npa.analysis.resumo import horarios_sem_medicao, resumo_por_destino
from npa.collectors.ping_parser import Status, Tentativa
from npa.config import Configuracao, Destino
from npa.relatorio import formatar, montar_relatorio
from npa.storage.banco import (
    conectar,
    encerrar_sessao,
    gravar_tentativa,
    iniciar_sessao,
    registrar_destino,
)

GATEWAY = Destino("Gateway", "192.168.2.1", "gateway")
GOOGLE = Destino("Google DNS", "8.8.8.8", "externo")
CONFIG = Configuracao(1.0, 1000, None, (GATEWAY, GOOGLE))
INICIO = datetime(2026, 12, 22, 20, 20, 7, tzinfo=timezone.utc)


@pytest.fixture
def banco(tmp_path):
    """Sessão fictícia com os horários 1, 2, 3 e 6 (4 e 5 viraram lacuna)."""
    conexao = conectar(tmp_path / "teste.db")
    ids = {d.nome: registrar_destino(conexao, d) for d in (GATEWAY, GOOGLE)}
    sessao = iniciar_sessao(conexao, INICIO, CONFIG, "Wi-Fi", "teste")
    for seq in (1, 2, 3, 6):
        horario = INICIO + timedelta(seconds=seq - 1)
        gravar_tentativa(conexao, sessao, ids["Gateway"], horario, seq, Tentativa(Status.RESPOSTA, 2.0, 64))
        resultado = Tentativa(Status.TEMPO_ESGOTADO) if seq == 3 else Tentativa(Status.RESPOSTA, 20.0, 103)
        gravar_tentativa(conexao, sessao, ids["Google DNS"], horario, seq, resultado)
    encerrar_sessao(conexao, sessao, INICIO + timedelta(seconds=6))
    yield conexao
    conexao.close()


def test_resumo_tem_uma_linha_por_destino_com_todas_as_metricas(banco):
    resumo = resumo_por_destino(carregar_tentativas(banco, 1))
    assert list(resumo.index) == ["Gateway", "Google DNS"]
    for coluna in ["perda_pct", "mediana_ms", "p95_ms", "variacao_media_ms", "disponibilidade_pct"]:
        assert coluna in resumo.columns
    assert resumo.loc["Google DNS", "perdidas"] == 1
    assert resumo.loc["Google DNS", "perda_pct"] == pytest.approx(25.0)


def test_conta_horarios_sem_medicao(banco):
    assert horarios_sem_medicao(carregar_tentativas(banco, 1)) == 2


@pytest.mark.parametrize(
    "valor, casas, texto",
    [(0.2129, 2, "0,21"), (100, 2, "100,00"), (1800, 0, "1800"), (None, 1, "-"), (float("nan"), 1, "-")],
)
def test_formatacao_com_virgula_e_traco_quando_nao_ha_valor(valor, casas, texto):
    assert formatar(valor, casas) == texto


def test_relatorio_mostra_contexto_em_horario_local(banco):
    texto = montar_relatorio(banco, 1)
    assert "Sessão 1 (Wi-Fi)" in texto
    assert "22/12/2026 17:20:07" in texto   # 20:20:07 UTC = 17:20:07 em Brasília
    assert "Horários sem medição (lacunas): 2" in texto
    assert "Gateway" in texto and "Google DNS" in texto


def test_relatorio_de_sessao_inexistente(banco):
    with pytest.raises(LookupError, match="não encontrada"):
        montar_relatorio(banco, 99)