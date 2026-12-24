"""Testes da detecção completa de eventos a partir das tentativas (dados fictícios)."""

from datetime import datetime, timedelta, timezone

import pandas as pd
import pytest

from npa.analysis.alertas import REDE_LOCAL, ACESSO, detectar_eventos, montar_limites
from npa.config import ConfigAlertas

INICIO = datetime(2026, 12, 22, 20, 0, tzinfo=timezone.utc)
PAPEIS = {"Gateway": "gateway", "Google DNS": "externo", "Cloudflare DNS": "externo"}
BASE = {"Gateway": 2.0, "Google DNS": 22.0, "Cloudflare DNS": 17.0}


def tentativas(piora: dict[str, float], de: int = 301, ate: int = 480, total: int = 900) -> pd.DataFrame:
    """15 min de coleta. Entre os seq de e ate, cada destino em piora ganha esse acréscimo de RTT."""
    linhas = []
    for seq in range(1, total + 1):
        for destino, base in BASE.items():
            extra = piora.get(destino, 0.0) if de <= seq <= ate else 0.0
            linhas.append(
                {
                    "sessao_id": 1,
                    "destino": destino,
                    "papel": PAPEIS[destino],
                    "horario_utc": INICIO + timedelta(seconds=seq - 1),
                    "seq": seq,
                    "status": "resposta",
                    "rtt_ms": base + extra,
                    "sucesso": True,
                }
            )
    return pd.DataFrame(linhas)


def test_sem_referencia_configurada_usa_a_mediana_do_destino():
    limites = montar_limites(tentativas({}), ConfigAlertas())
    assert limites["Gateway"].referencia_ms == 2.0
    assert limites["Google DNS"].referencia_ms == 22.0
    assert limites["Gateway"].margem_atencao_ms == 2.0   # vem da configuração


def test_referencia_configurada_tem_prioridade():
    limites = montar_limites(tentativas({}), ConfigAlertas(), {"Gateway": 5.0})
    assert limites["Gateway"].referencia_ms == 5.0
    assert limites["Google DNS"].referencia_ms == 22.0


def test_sessao_estavel_nao_gera_eventos():
    assert detectar_eventos(tentativas({}), ConfigAlertas()).empty


def test_piora_em_todos_os_destinos_e_localizada_na_rede_local():
    # +5 ms durante 3 minutos em todos: acima da margem de 2 ms.
    lista = detectar_eventos(tentativas({"Gateway": 5, "Google DNS": 5, "Cloudflare DNS": 5}), ConfigAlertas())
    assert len(lista) == 3
    assert set(lista["localizacao"]) == {REDE_LOCAL}


def test_piora_so_nos_externos_e_localizada_no_acesso():
    lista = detectar_eventos(tentativas({"Google DNS": 5, "Cloudflare DNS": 5}), ConfigAlertas())
    assert set(lista["destino"]) == {"Google DNS", "Cloudflare DNS"}
    assert set(lista["localizacao"]) == {ACESSO}


def test_margem_maior_na_configuracao_ignora_a_mesma_piora():
    piora = {"Gateway": 5, "Google DNS": 5, "Cloudflare DNS": 5}
    assert detectar_eventos(tentativas(piora), ConfigAlertas(margem_atencao_ms=6)).empty