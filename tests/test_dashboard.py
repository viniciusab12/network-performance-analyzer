"""Testes do dashboard com o simulador de páginas do Streamlit (dados fictícios)."""

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

pytest.importorskip("streamlit")  # o dashboard é uma dependência opcional
from streamlit.testing.v1 import AppTest  # noqa: E402

from npa.collectors.ping_parser import Status, Tentativa  # noqa: E402
from npa.config import Configuracao, Destino  # noqa: E402
from npa.storage.banco import (  # noqa: E402
    conectar,
    encerrar_sessao,
    gravar_tentativa,
    iniciar_sessao,
    registrar_destino,
)

APP = str(Path(__file__).resolve().parents[1] / "dashboard" / "app.py")
INICIO = datetime(2026, 12, 22, 20, 20, 7, tzinfo=timezone.utc)


def escrever_config(pasta: Path, banco: Path) -> Path:
    config = pasta / "config.toml"
    config.write_text(
        f'[banco]\narquivo = "{banco.as_posix()}"\n'
        '[[destinos]]\nnome = "Gateway"\nendereco = "192.168.2.1"\npapel = "gateway"\n'
        '[[destinos]]\nnome = "Google DNS"\nendereco = "8.8.8.8"\npapel = "externo"\n',
        encoding="utf-8",
    )
    return config


@pytest.fixture
def ambiente(tmp_path, monkeypatch):
    """Banco com uma sessão fictícia de 5 horários para cada destino."""
    banco = tmp_path / "npa.db"
    conexao = conectar(banco)
    destinos = [Destino("Gateway", "192.168.2.1", "gateway"), Destino("Google DNS", "8.8.8.8", "externo")]
    ids = [registrar_destino(conexao, d) for d in destinos]
    sessao = iniciar_sessao(conexao, INICIO, Configuracao(1.0, 1000, None, tuple(destinos)), "Wi-Fi", "teste")
    for seq in range(1, 6):
        horario = INICIO + timedelta(seconds=seq - 1)
        gravar_tentativa(conexao, sessao, ids[0], horario, seq, Tentativa(Status.RESPOSTA, 2.0, 64))
        gravar_tentativa(conexao, sessao, ids[1], horario, seq, Tentativa(Status.RESPOSTA, 20.0, 103))
    encerrar_sessao(conexao, sessao, INICIO + timedelta(seconds=5))
    conexao.close()
    monkeypatch.setenv("NPA_CONFIG", str(escrever_config(tmp_path, banco)))
    return tmp_path


def test_pagina_abre_sem_erros_e_mostra_os_destinos(ambiente):
    pagina = AppTest.from_file(APP, default_timeout=30).run()
    assert not pagina.exception
    assert pagina.title[0].value == "Network Performance Analyzer"
    rotulos = [m.label for m in pagina.metric]
    assert rotulos.count("Mediana do RTT") == 2
    assert pagina.metric[0].value == "2,0 ms"


def test_sem_banco_mostra_erro_claro(tmp_path, monkeypatch):
    monkeypatch.setenv("NPA_CONFIG", str(escrever_config(tmp_path, tmp_path / "nao_existe.db")))
    pagina = AppTest.from_file(APP, default_timeout=30).run()
    assert not pagina.exception
    assert "Banco não encontrado" in pagina.error[0].value
    

def test_pagina_mostra_o_grafico_de_rtt(ambiente):
    pagina = AppTest.from_file(APP, default_timeout=30).run()
    assert len(pagina.get("plotly_chart")) == 1  # só o de RTT: a sessão não tem perdas
    assert any("Nenhuma perda" in aviso.value for aviso in pagina.info)


def test_filtro_de_destino_muda_os_cartoes(ambiente):
    pagina = AppTest.from_file(APP, default_timeout=30).run()
    pagina.sidebar.multiselect[0].set_value(["Gateway"]).run()
    assert not pagina.exception
    assert [m.label for m in pagina.metric].count("Mediana do RTT") == 1