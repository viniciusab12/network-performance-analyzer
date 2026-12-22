"""Testes do parser do ping com saídas reais capturadas no Windows."""

from pathlib import Path

import pytest

from npa.collectors.ping_parser import (
    Status,
    decodificar,
    interpretar_linha,
    interpretar_saida,
)

FIXTURES = Path(__file__).parent / "fixtures"


def ler_fixture(nome):
    return interpretar_saida(decodificar((FIXTURES / nome).read_bytes()))


def test_decodifica_acentos_da_saida_do_windows():
    texto = decodificar((FIXTURES / "inacessivel.txt").read_bytes())
    assert "inacessível" in texto
    assert "Estatísticas" in texto


def test_resposta_normal():
    tentativas = ler_fixture("resposta.txt")
    assert len(tentativas) == 5
    assert all(t.status is Status.RESPOSTA for t in tentativas)
    assert [t.rtt_ms for t in tentativas] == [21, 22, 22, 23, 29]
    assert all(t.ttl == 102 for t in tentativas)
    assert not any(t.abaixo_resolucao for t in tentativas)


def test_resposta_abaixo_de_1ms():
    tentativas = ler_fixture("menor_que_1ms.txt")
    assert len(tentativas) == 5
    assert all(t.sucesso for t in tentativas)
    assert all(t.rtt_ms == 0.5 for t in tentativas)
    assert all(t.abaixo_resolucao for t in tentativas)


def test_tempo_esgotado():
    tentativas = ler_fixture("tempo_esgotado.txt")
    assert len(tentativas) == 5
    assert all(t.status is Status.TEMPO_ESGOTADO for t in tentativas)
    assert all(t.rtt_ms is None for t in tentativas)


def test_inacessivel_nao_conta_como_resposta():
    # O Windows informa "Recebidos = 5, 0% de perda" nesta saída.
    # Para o projeto, as 5 tentativas são falhas.
    tentativas = ler_fixture("inacessivel.txt")
    assert len(tentativas) == 5
    assert all(t.status is Status.INACESSIVEL for t in tentativas)
    assert not any(t.sucesso for t in tentativas)


@pytest.mark.parametrize(
    "linha",
    [
        "",
        "Disparando 8.8.8.8 com 32 bytes de dados:",
        "Estatísticas do Ping para 8.8.8.8:",
        "    Pacotes: Enviados = 5, Recebidos = 5, Perdidos = 0 (0% de",
        "    Mínimo = 21ms, Máximo = 29ms, Média = 23ms",
    ],
)
def test_linhas_que_nao_sao_tentativas_sao_ignoradas(linha):
    assert interpretar_linha(linha) is None


@pytest.mark.parametrize(
    "linha, status, rtt_ms",
    [
        ("Reply from 8.8.8.8: bytes=32 time=14ms TTL=117", Status.RESPOSTA, 14),
        ("Reply from 127.0.0.1: bytes=32 time<1ms TTL=128", Status.RESPOSTA, 0.5),
        ("Request timed out.", Status.TEMPO_ESGOTADO, None),
        ("Reply from 192.168.2.115: Destination host unreachable.", Status.INACESSIVEL, None),
    ],
)
def test_windows_em_ingles(linha, status, rtt_ms):
    tentativa = interpretar_linha(linha)
    assert tentativa.status is status
    assert tentativa.rtt_ms == rtt_ms