"""Testes dos eventos com histerese (sequências fictícias de severidade).

Cada caractere é uma janela: N = Normal, A = Atenção, D = Degradado, _ = janela faltando.
"""

from datetime import datetime, timedelta, timezone

import pandas as pd

from npa.analysis.alertas import ATENCAO, DEGRADADO, NORMAL, eventos

INICIO = datetime(2026, 12, 22, 20, 0, tzinfo=timezone.utc)
CODIGOS = {"N": NORMAL, "A": ATENCAO, "D": DEGRADADO}


def janelas(sequencia: str) -> pd.DataFrame:
    """A k-ésima janela (k a partir de 0) começa no seq 1 + 10k e termina no 60 + 10k."""
    linhas = []
    for k, c in enumerate(sequencia):
        if c == "_":
            continue
        linhas.append(
            {
                "destino": "Google DNS",
                "sessao_id": 1,
                "seq_inicio": 1 + 10 * k,
                "seq_fim": 60 + 10 * k,
                "inicio_utc": INICIO + timedelta(seconds=10 * k),
                "severidade": CODIGOS[c],
                "mediana_ms": 30.0 if c != "N" else 20.0,
                "perda_pct": 0.0,
                "motivos": "RTT" if c != "N" else "",
            }
        )
    return pd.DataFrame(linhas)


def test_duas_janelas_ruins_nao_abrem_evento():
    assert eventos(janelas("NNAANNNN")).empty


def test_tres_janelas_ruins_abrem_um_evento():
    lista = eventos(janelas("NAAAANNNN"))
    assert len(lista) == 1
    evento = lista.iloc[0]
    assert evento["janelas"] == 4
    assert evento["seq_inicio"] == 11    # primeira janela ruim (k = 1)
    assert evento["seq_fim"] == 100      # última janela ruim (k = 4): 60 + 40
    assert evento["duracao_s"] == 90
    assert evento["severidade_max"] == ATENCAO


def test_uma_janela_normal_no_meio_nao_fecha_o_evento():
    # Histerese: um N isolado não basta para fechar; são precisos 3 seguidos.
    lista = eventos(janelas("AAANADNNN"))
    assert len(lista) == 1
    assert lista.iloc[0]["janelas"] == 5
    assert lista.iloc[0]["severidade_max"] == DEGRADADO


def test_tres_normais_fecham_e_um_novo_evento_pode_abrir():
    assert len(eventos(janelas("AAANNNAAA"))) == 2


def test_evento_aberto_no_fim_da_sessao_e_registrado():
    lista = eventos(janelas("NNNAAAA"))
    assert len(lista) == 1
    assert lista.iloc[0]["janelas"] == 4


def test_lacuna_encerra_o_evento_e_zera_a_contagem():
    # AAA abre; a lacuna fecha. Depois, AA não chega a abrir outro.
    lista = eventos(janelas("AAA_AANNN"))
    assert len(lista) == 1
    assert lista.iloc[0]["janelas"] == 3