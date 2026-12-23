"""Testes da localização provável da falha (severidades fictícias).

Cada texto é uma sequência de janelas: N = Normal, A = Atenção, D = Degradado.
"""

from datetime import datetime, timedelta, timezone

import pandas as pd
import pytest

from npa.analysis.alertas import (
    ACESSO,
    ACESSO_OU_DESTINO,
    ATENCAO,
    DEGRADADO,
    GATEWAY_ICMP,
    NORMAL,
    REDE_LOCAL,
    eventos,
    localizar_eventos,
    localizar_janelas,
)

INICIO = datetime(2026, 12, 22, 20, 0, tzinfo=timezone.utc)
CODIGOS = {"N": NORMAL, "A": ATENCAO, "D": DEGRADADO}
PAPEIS = {"Gateway": "gateway", "Cloudflare DNS": "externo", "Google DNS": "externo"}


def classificadas(**sequencias: str) -> pd.DataFrame:
    """classificadas(gateway="NAAA", cloudflare="NAAA", google="NNNN")"""
    nomes = {"gateway": "Gateway", "cloudflare": "Cloudflare DNS", "google": "Google DNS"}
    linhas = []
    for chave, sequencia in sequencias.items():
        for k, c in enumerate(sequencia):
            linhas.append(
                {
                    "destino": nomes[chave],
                    "sessao_id": 1,
                    "seq_inicio": 1 + 10 * k,
                    "seq_fim": 60 + 10 * k,
                    "inicio_utc": INICIO + timedelta(seconds=10 * k),
                    "severidade": CODIGOS[c],
                    "mediana_ms": 30.0,
                    "perda_pct": 0.0,
                    "motivos": "RTT" if c != "N" else "",
                }
            )
    return pd.DataFrame(linhas)


def local_da_janela(**sequencias):
    """Localização da única janela descrita (cada sequência com 1 caractere)."""
    return localizar_janelas(classificadas(**sequencias), PAPEIS).iloc[0]["localizacao"]


@pytest.mark.parametrize(
    "gateway, cloudflare, google, esperado",
    [
        ("N", "N", "N", None),
        ("A", "A", "A", REDE_LOCAL),
        ("D", "A", "N", REDE_LOCAL),
        ("N", "A", "D", ACESSO),
        ("A", "N", "N", GATEWAY_ICMP),
        ("N", "N", "A", "Destino ou rota até ele: Google DNS"),
    ],
)
def test_regras_de_localizacao(gateway, cloudflare, google, esperado):
    assert local_da_janela(gateway=gateway, cloudflare=cloudflare, google=google) == esperado


def test_com_um_so_externo_nao_separa_operadora_de_destino():
    assert local_da_janela(gateway="N", google="A") == ACESSO_OU_DESTINO


def test_sem_gateway_nao_ha_conclusao():
    assert local_da_janela(cloudflare="A", google="A") is None


def test_evento_recebe_a_localizacao_mais_frequente():
    # Os três pioram juntos por 4 janelas: um evento por destino, todos na rede local.
    tabela = classificadas(gateway="NAAAANNN", cloudflare="NAAAANNN", google="NAAAANNN")
    lista = localizar_eventos(eventos(tabela), localizar_janelas(tabela, PAPEIS))
    assert len(lista) == 3
    assert set(lista["localizacao"]) == {REDE_LOCAL}
    assert (lista["localizacao_pct"] == 100).all()


def test_so_os_externos_pioram():
    tabela = classificadas(gateway="NNNNNNNN", cloudflare="NAAAANNN", google="NAAAANNN")
    lista = localizar_eventos(eventos(tabela), localizar_janelas(tabela, PAPEIS))
    assert set(lista["localizacao"]) == {ACESSO}