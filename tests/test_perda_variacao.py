"""Testes de perda e variação de RTT, com valores conferidos à mão.

As tabelas abaixo são fictícias, montadas para cada caso de teste.
"""

import math

import pandas as pd
import pytest

from npa.analysis.metricas import limite_superior_wilson, perda, variacao_rtt


def tabela(status, rtts, seqs=None, sessoes=None, destino="Google DNS"):
    n = len(status)
    return pd.DataFrame(
        {
            "destino": [destino] * n,
            "sessao_id": sessoes or [1] * n,
            "seq": seqs or list(range(1, n + 1)),
            "status": status,
            "rtt_ms": rtts,
            "sucesso": [s == "resposta" for s in status],
        }
    )


NAN = float("nan")


# --- Perda ------------------------------------------------------------------


def test_perda_conta_tempo_esgotado_e_inacessivel():
    status = ["resposta"] * 7 + ["tempo_esgotado", "inacessivel", "resposta"]
    rtts = [20] * 7 + [NAN, NAN, 20]
    linha = perda(tabela(status, rtts)).loc["Google DNS"]
    assert linha["enviadas"] == 10
    assert linha["perdidas"] == 2
    assert linha["perda_pct"] == pytest.approx(20.0)


def test_erro_local_fica_fora_da_perda():
    status = ["resposta", "erro", "resposta", "tempo_esgotado"]
    linha = perda(tabela(status, [20, NAN, 20, NAN])).loc["Google DNS"]
    assert linha["enviadas"] == 3
    assert linha["erros"] == 1
    assert linha["perda_pct"] == pytest.approx(100 / 3)


def test_limite_de_wilson_sem_nenhuma_perda():
    # Com 0 perdas, a fórmula se reduz a z² / (n + z²) = 3,8416 / 1803,8416.
    assert limite_superior_wilson(0, 1800) == pytest.approx(3.8416 / 1803.8416)
    # Ou seja: 0 perdas em 1.800 tentativas ainda é compatível com até ~0,21%.
    assert 100 * limite_superior_wilson(0, 1800) == pytest.approx(0.213, abs=0.001)


def test_limite_de_wilson_fica_acima_da_perda_observada():
    assert limite_superior_wilson(2, 10) > 2 / 10


def test_limite_sem_tentativas_e_vazio():
    assert math.isnan(limite_superior_wilson(0, 0))


# --- Variação de RTT --------------------------------------------------------


def test_variacao_media_entre_respostas_consecutivas():
    # Diferenças: |4-2| = 2, |3-4| = 1, |3-3| = 0, |10-3| = 7. Média = 10 / 4 = 2,5.
    status = ["resposta"] * 5
    linha = variacao_rtt(tabela(status, [2, 4, 3, 3, 10])).loc["Google DNS"]
    assert linha["pares"] == 4
    assert linha["variacao_media_ms"] == pytest.approx(2.5)


def test_par_separado_por_perda_nao_entra():
    # seq 3 perdida: só valem os pares (1,2) = 2 e (4,5) = 7. Média = 4,5.
    status = ["resposta", "resposta", "tempo_esgotado", "resposta", "resposta"]
    linha = variacao_rtt(tabela(status, [2, 4, NAN, 3, 10])).loc["Google DNS"]
    assert linha["pares"] == 2
    assert linha["variacao_media_ms"] == pytest.approx(4.5)


def test_par_separado_por_lacuna_nao_entra():
    # seq 2 -> 5: horários 3 e 4 pulados. Só vale o par (1,2) = 2.
    status = ["resposta"] * 3
    linha = variacao_rtt(tabela(status, [2, 4, 30], seqs=[1, 2, 5])).loc["Google DNS"]
    assert linha["pares"] == 1
    assert linha["variacao_media_ms"] == pytest.approx(2.0)


def test_sessoes_diferentes_nao_formam_par():
    # Última tentativa da sessão 1 e primeira da sessão 2 não são vizinhas.
    status = ["resposta"] * 4
    t = tabela(status, [2, 4, 50, 52], seqs=[1, 2, 1, 2], sessoes=[1, 1, 2, 2])
    linha = variacao_rtt(t).loc["Google DNS"]
    assert linha["pares"] == 2
    assert linha["variacao_media_ms"] == pytest.approx(2.0)