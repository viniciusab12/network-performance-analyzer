"""Testes das janelas deslizantes (dados fictícios, conferidos à mão)."""

from datetime import datetime, timedelta, timezone

import pandas as pd
import pytest

from npa.analysis.alertas import janelas

INICIO = datetime(2026, 12, 22, 20, 0, tzinfo=timezone.utc)


def tabela(rtts, perdas=(), seqs=None):
    """Tentativas do Google DNS. rtts[i] é o RTT do seq i+1; seqs em perdas viram tempo esgotado."""
    seqs = seqs or list(range(1, len(rtts) + 1))
    status = ["tempo_esgotado" if s in perdas else "resposta" for s in seqs]
    return pd.DataFrame(
        {
            "destino": "Google DNS",
            "sessao_id": 1,
            "seq": seqs,
            "horario_utc": [INICIO + timedelta(seconds=s - 1) for s in seqs],
            "status": status,
            "rtt_ms": [float("nan") if st != "resposta" else r for st, r in zip(status, rtts)],
            "sucesso": [st == "resposta" for st in status],
        }
    )


def test_quantidade_de_janelas():
    # 120 horários, janelas de 60 andando de 10: começam em 1, 11, ..., 61 -> 7 janelas.
    resultado = janelas(tabela([20.0] * 120))
    assert list(resultado["seq_inicio"]) == [1, 11, 21, 31, 41, 51, 61]
    assert list(resultado["seq_fim"]) == [60, 70, 80, 90, 100, 110, 120]


def test_mediana_acompanha_uma_mudanca_sustentada():
    # seq 1-60 em 20 ms e 61-120 em 100 ms.
    resultado = janelas(tabela([20.0] * 60 + [100.0] * 60)).set_index("seq_inicio")
    assert resultado.loc[1, "mediana_ms"] == 20
    assert resultado.loc[31, "mediana_ms"] == 60    # 30 valores de 20 e 30 de 100
    assert resultado.loc[61, "mediana_ms"] == 100


def test_pico_isolado_nao_mexe_na_mediana():
    rtts = [20.0] * 120
    rtts[49] = 300.0  # um pico de 300 ms no seq 50
    assert (janelas(tabela(rtts))["mediana_ms"] == 20).all()


def test_perda_na_janela():
    # 3 perdas (seq 10, 11 e 12) em 60 tentativas = 5%.
    resultado = janelas(tabela([20.0] * 120, perdas={10, 11, 12})).set_index("seq_inicio")
    assert resultado.loc[1, "perdidas"] == 3
    assert resultado.loc[1, "perda_pct"] == pytest.approx(5.0)
    assert resultado.loc[61, "perdidas"] == 0


def test_janela_com_poucas_medidas_e_descartada():
    # Lacuna do seq 21 ao 60: a janela 1-60 tem só 20 medidas e sai; a 41-100 tem 40 e fica.
    seqs = list(range(1, 21)) + list(range(61, 121))
    resultado = janelas(tabela([20.0] * len(seqs), seqs=seqs))
    assert 1 not in set(resultado["seq_inicio"])
    assert 41 in set(resultado["seq_inicio"])


def test_variacao_usa_so_pares_dentro_da_janela():
    # RTT alterna 10, 30, 10, 30...: toda diferença entre vizinhos é 20 ms.
    rtts = [10.0, 30.0] * 60
    assert (janelas(tabela(rtts))["variacao_media_ms"] == 20).all()