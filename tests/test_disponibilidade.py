"""Testes de interrupções e disponibilidade observada.

As tabelas são fictícias: R = resposta, F = falha (tempo esgotado), E = erro local.
"""

from datetime import datetime, timedelta, timezone

import pandas as pd
import pytest

from npa.analysis.metricas import disponibilidade, interrupcoes

INICIO = datetime(2026, 12, 22, 20, 0, tzinfo=timezone.utc)
STATUS = {"R": "resposta", "F": "tempo_esgotado", "E": "erro"}


def tabela(codigos: str, seqs=None, sessao_id=1):
    """Monta tentativas a partir de um texto como "RRFFFR"."""
    seqs = seqs or list(range(1, len(codigos) + 1))
    status = [STATUS[c] for c in codigos]
    return pd.DataFrame(
        {
            "destino": "Google DNS",
            "sessao_id": sessao_id,
            "seq": seqs,
            "horario_utc": [INICIO + timedelta(seconds=s - 1) for s in seqs],
            "status": status,
            "rtt_ms": [20.0 if s == "resposta" else float("nan") for s in status],
            "sucesso": [s == "resposta" for s in status],
        }
    )


def test_nove_falhas_seguidas_nao_sao_interrupcao():
    t = tabela("R" * 10 + "F" * 9 + "R" * 10)
    assert interrupcoes(t).empty
    assert disponibilidade(t).loc["Google DNS", "disponibilidade_pct"] == 100


def test_dez_falhas_seguidas_formam_uma_interrupcao():
    t = tabela("R" * 10 + "F" * 10 + "R" * 10)
    lista = interrupcoes(t)
    assert len(lista) == 1
    assert lista.loc[0, "falhas"] == 10
    assert lista.loc[0, "duracao_s"] == 10
    assert lista.loc[0, "inicio_utc"] == INICIO + timedelta(seconds=10)  # seq 11
    # 10 s interrompidos em 30 s observados: 1 - 10/30 = 66,67%.
    linha = disponibilidade(t).loc["Google DNS"]
    assert linha["observado_s"] == 30
    assert linha["disponibilidade_pct"] == pytest.approx(200 / 3)


def test_perda_alta_espalhada_nao_derruba_a_disponibilidade():
    # 50% de perda, mas nunca duas falhas seguidas: o destino nunca ficou fora do ar.
    t = tabela("RF" * 20)
    assert disponibilidade(t).loc["Google DNS", "disponibilidade_pct"] == 100


def test_lacuna_de_coleta_separa_as_falhas():
    # seq 1-6 falham, seq 7-9 não foram medidas (lacuna), seq 10-15 falham.
    # São duas sequências de 6, nenhuma chega a 10.
    seqs = list(range(1, 7)) + list(range(10, 16))
    t = tabela("F" * 12, seqs=seqs)
    assert interrupcoes(t).empty


def test_erro_local_separa_as_falhas_e_fica_fora_do_tempo_observado():
    t = tabela("F" * 6 + "E" + "F" * 6)
    assert interrupcoes(t).empty
    assert disponibilidade(t).loc["Google DNS", "observado_s"] == 12


def test_interrupcao_no_fim_da_sessao_tambem_conta():
    t = tabela("R" * 5 + "F" * 12)
    lista = interrupcoes(t)
    assert len(lista) == 1
    assert lista.loc[0, "falhas"] == 12