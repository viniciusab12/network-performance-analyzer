"""Testes da classificação das janelas (valores fictícios)."""

import pandas as pd
import pytest

from npa.analysis.alertas import ATENCAO, DEGRADADO, NORMAL, Limites, classificar_janelas

NAN = float("nan")
# Referência de 20 ms: Atenção acima de 23 ms (20 + 3) e Degradado acima de 30 ms (20 + 10).
LIMITES = {"Google DNS": Limites(referencia_ms=20.0)}


def janela(mediana=20.0, perda=0.0, variacao=5.0, destino="Google DNS"):
    return pd.DataFrame(
        {"destino": [destino], "mediana_ms": [mediana], "perda_pct": [perda], "variacao_media_ms": [variacao]}
    )


def classificar(**valores):
    return classificar_janelas(janela(**valores), LIMITES).iloc[0]


@pytest.mark.parametrize(
    "mediana, esperado",
    [(20.0, NORMAL), (23.0, NORMAL), (23.5, ATENCAO), (30.0, ATENCAO), (31.0, DEGRADADO)],
)
def test_rtt_em_relacao_a_referencia(mediana, esperado):
    assert classificar(mediana=mediana)["severidade"] == esperado


@pytest.mark.parametrize("perda, esperado", [(0.0, NORMAL), (3.3, ATENCAO), (10.0, DEGRADADO)])
def test_perda(perda, esperado):
    assert classificar(perda=perda)["severidade"] == esperado


def test_severidade_e_a_pior_entre_os_indicadores():
    linha = classificar(mediana=25.0, perda=10.0)
    assert linha["severidade"] == DEGRADADO
    assert linha["motivos"] == "RTT, perda"


def test_janela_toda_perdida_e_degradada_pela_perda():
    # Sem nenhuma resposta, a mediana fica vazia: quem decide é a perda de 100%.
    linha = classificar(mediana=NAN, perda=100.0, variacao=NAN)
    assert linha["severidade"] == DEGRADADO
    assert linha["motivos"] == "perda"


def test_destino_sem_limites_gera_erro_claro():
    with pytest.raises(KeyError, match="Gateway"):
        classificar_janelas(janela(destino="Gateway"), LIMITES)