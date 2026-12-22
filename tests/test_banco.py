"""Testes da gravação em SQLite. Cada teste usa um banco novo numa pasta temporária."""

import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from npa.collectors.ping_parser import Status, Tentativa
from npa.config import Configuracao, Destino
from npa.storage.banco import (
    conectar,
    encerrar_sessao,
    gravar_tentativa,
    iniciar_sessao,
    para_texto_utc,
    registrar_destino,
)

GATEWAY = Destino("Gateway", "192.168.2.1", "gateway")
CONFIG = Configuracao(1.0, 1000, None, (GATEWAY,))
INICIO = datetime(2026, 12, 22, 20, 0, 0, tzinfo=timezone.utc)


@pytest.fixture
def banco(tmp_path):
    conexao = conectar(tmp_path / "dados" / "teste.db")
    yield conexao
    conexao.close()


@pytest.fixture
def sessao(banco):
    destino_id = registrar_destino(banco, GATEWAY)
    sessao_id = iniciar_sessao(banco, INICIO, CONFIG, interface="Wi-Fi")
    return sessao_id, destino_id


def test_cria_as_tabelas(banco):
    tabelas = {linha[0] for linha in banco.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert {"destinos", "sessoes", "tentativas"} <= tabelas


def test_mesmo_endereco_devolve_o_mesmo_destino(banco):
    assert registrar_destino(banco, GATEWAY) == registrar_destino(banco, GATEWAY)


def test_grava_e_le_uma_tentativa(banco, sessao):
    sessao_id, destino_id = sessao
    gravar_tentativa(banco, sessao_id, destino_id, INICIO, 1, Tentativa(Status.RESPOSTA, 21.0, 102))
    linha = banco.execute("SELECT horario_utc, seq, status, rtt_ms, ttl FROM tentativas").fetchone()
    assert linha == ("2026-12-22T20:00:00+00:00", 1, "resposta", 21.0, 102)


def test_tempo_esgotado_fica_sem_rtt(banco, sessao):
    sessao_id, destino_id = sessao
    gravar_tentativa(banco, sessao_id, destino_id, INICIO, 1, Tentativa(Status.TEMPO_ESGOTADO))
    assert banco.execute("SELECT status, rtt_ms FROM tentativas").fetchone() == ("tempo_esgotado", None)


def test_horario_de_brasilia_e_gravado_em_utc():
    brasilia = timezone(timedelta(hours=-3))
    assert para_texto_utc(datetime(2026, 12, 22, 17, 0, tzinfo=brasilia)) == "2026-12-22T20:00:00+00:00"


def test_recusa_horario_sem_fuso():
    with pytest.raises(ValueError, match="sem fuso"):
        para_texto_utc(datetime(2026, 12, 22, 17, 0))


def test_mesma_sequencia_nao_pode_ser_gravada_duas_vezes(banco, sessao):
    sessao_id, destino_id = sessao
    tentativa = Tentativa(Status.RESPOSTA, 21.0, 102)
    gravar_tentativa(banco, sessao_id, destino_id, INICIO, 1, tentativa)
    with pytest.raises(sqlite3.IntegrityError):
        gravar_tentativa(banco, sessao_id, destino_id, INICIO, 1, tentativa)


def test_banco_recusa_status_desconhecido(banco, sessao):
    sessao_id, destino_id = sessao
    with pytest.raises(sqlite3.IntegrityError):
        banco.execute(
            "INSERT INTO tentativas (sessao_id, destino_id, horario_utc, seq, status) VALUES (?, ?, ?, ?, ?)",
            (sessao_id, destino_id, "2026-12-22T20:00:00+00:00", 1, "ok"),
        )


def test_banco_recusa_tentativa_de_sessao_inexistente(banco, sessao):
    _, destino_id = sessao
    with pytest.raises(sqlite3.IntegrityError):
        gravar_tentativa(banco, 999, destino_id, INICIO, 1, Tentativa(Status.RESPOSTA, 21.0, 102))


def test_encerrar_sessao_grava_o_fim(banco, sessao):
    sessao_id, _ = sessao
    encerrar_sessao(banco, sessao_id, INICIO + timedelta(minutes=30))
    fim = banco.execute("SELECT fim_utc FROM sessoes WHERE id = ?", (sessao_id,)).fetchone()[0]
    assert fim == "2026-12-22T20:30:00+00:00"