"""Testes das estatísticas de RTT, com valores conferidos à mão."""

import math

import pandas as pd
import pytest

from npa.analysis.metricas import estatisticas_rtt, percentil

# Dez RTTs fictícios, já em ordem, escolhidos para dar contas fáceis.
RTTS = [2, 2, 2, 3, 3, 4, 5, 8, 20, 40]


@pytest.mark.parametrize(
    "p, esperado",
    [
        (0.50, 3),   # posto ceil(0,50 x 10) = 5  -> 5º valor
        (0.90, 20),  # posto ceil(0,90 x 10) = 9  -> 9º valor
        (0.95, 40),  # posto ceil(0,95 x 10) = 10 -> 10º valor
    ],
)
def test_percentil_pelo_posto_mais_proximo(p, esperado):
    assert percentil(RTTS, p, minimo_acima=0) == esperado


def test_percentil_e_sempre_um_valor_medido():
    # Pela interpolação linear (padrão do Pandas), o P95 daria 31 ms,
    # um valor que nunca foi medido.
    assert pd.Series(RTTS).quantile(0.95) == pytest.approx(31.0)
    assert percentil(RTTS, 0.95, minimo_acima=0) in RTTS


def test_percentil_ignora_valores_vazios():
    assert percentil([float("nan"), 5, 1, 3], 0.5, minimo_acima=0) == 3


@pytest.mark.parametrize(
    "n, p, informado",
    [
        (199, 0.95, False),
        (200, 0.95, True),
        (999, 0.99, False),
        (1000, 0.99, True),
    ],
)
def test_percentil_exige_amostras_suficientes(n, p, informado):
    valores = list(range(1, n + 1))
    assert (percentil(valores, p) is not None) == informado


def test_p95_de_1_a_200():
    # Posto ceil(0,95 x 200) = 190 -> o 190º valor da lista 1, 2, ..., 200.
    assert percentil(range(1, 201), 0.95) == 190


def test_estatisticas_por_destino_ignoram_as_perdas():
    tentativas = pd.DataFrame(
        {
            "destino": ["Gateway"] * 11,
            "sucesso": [True] * 10 + [False],
            "rtt_ms": RTTS + [float("nan")],
        }
    )
    linha = estatisticas_rtt(tentativas).loc["Gateway"]
    assert linha["respostas"] == 10
    assert linha["media_ms"] == pytest.approx(8.9)    # 89 / 10
    assert linha["mediana_ms"] == pytest.approx(3.5)  # média do 5º e do 6º: (3 + 4) / 2
    assert linha["min_ms"] == 2
    assert linha["max_ms"] == 40
    # Desvio amostral: soma dos quadrados dos desvios = 1342,9; dividido por 9; raiz.
    assert linha["desvio_ms"] == pytest.approx(math.sqrt(1342.9 / 9))
    # Só 10 respostas: amostra insuficiente para P95 e P99.
    assert linha["p95_ms"] is None
    assert linha["p99_ms"] is None