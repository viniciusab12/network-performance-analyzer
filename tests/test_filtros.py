"""Testes do filtro por destino e período usado pelo dashboard (dados fictícios)."""

from datetime import timedelta, timezone

import pandas as pd
import pytest

from npa.analysis.dados import filtrar_tentativas

INICIO = pd.Timestamp("2026-12-22 20:00:00", tz="UTC")


@pytest.fixture
def tentativas():
    """Dois destinos, horários 20:00:00 a 20:00:04 (5 por destino)."""
    linhas = []
    for destino in ("Gateway", "Google DNS"):
        for i in range(5):
            linhas.append({"destino": destino, "horario_utc": INICIO + timedelta(seconds=i)})
    return pd.DataFrame(linhas)


def test_sem_filtro_devolve_tudo(tentativas):
    assert len(filtrar_tentativas(tentativas)) == 10


def test_filtra_por_destino(tentativas):
    resultado = filtrar_tentativas(tentativas, destinos=["Gateway"])
    assert set(resultado["destino"]) == {"Gateway"}
    assert len(resultado) == 5


def test_periodo_inclui_as_duas_pontas(tentativas):
    resultado = filtrar_tentativas(
        tentativas, inicio=INICIO + timedelta(seconds=1), fim=INICIO + timedelta(seconds=3)
    )
    assert len(resultado) == 6  # segundos 1, 2 e 3, nos dois destinos


def test_periodo_em_horario_de_brasilia(tentativas):
    # 17:00:02 em Brasília = 20:00:02 UTC: sobram os segundos 2, 3 e 4.
    brasilia = timezone(timedelta(hours=-3))
    resultado = filtrar_tentativas(tentativas, inicio=pd.Timestamp("2026-12-22 17:00:02", tz=brasilia))
    assert len(resultado) == 6