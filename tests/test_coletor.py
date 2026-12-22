"""Testes do laço de coleta com relógio e ping falsos (sem rede e sem esperar)."""

import itertools
from datetime import datetime, timedelta, timezone

import pytest

from npa.collectors.coletor import coletar
from npa.collectors.ping_parser import Status, Tentativa
from npa.config import Configuracao, Destino
from npa.storage.banco import conectar

DESTINOS = (
    Destino("Gateway", "192.168.2.1", "gateway"),
    Destino("Cloudflare DNS", "1.1.1.1", "externo"),
    Destino("Google DNS", "8.8.8.8", "externo"),
)
CONFIG = Configuracao(1.0, 1000, None, DESTINOS)


class RelogioFalso:
    """Simula time.monotonic e time.sleep, sem esperar de verdade.

    excesso_por_espera: cada espera passa um pouco do pedido, como o sleep real.
    suspensao: (n, segundos) faz a n-ésima espera durar segundos a mais.
    ctrl_c_na_espera: na n-ésima espera, simula o usuário apertando Ctrl+C.
    """

    def __init__(self, excesso_por_espera=0.0, suspensao=None, ctrl_c_na_espera=None):
        self.t = 100.0
        self.excesso = excesso_por_espera
        self.suspensao = suspensao
        self.ctrl_c_na_espera = ctrl_c_na_espera
        self.esperas = 0

    def relogio(self):
        return self.t

    def dormir(self, segundos):
        self.esperas += 1
        if self.esperas == self.ctrl_c_na_espera:
            raise KeyboardInterrupt
        self.t += segundos + self.excesso
        if self.suspensao and self.esperas == self.suspensao[0]:
            self.t += self.suspensao[1]


def ping_falso(endereco, timeout_ms):
    return Tentativa(Status.RESPOSTA, 20.0, 64)


def agora_falso():
    contador = itertools.count()
    inicio = datetime(2026, 12, 22, 20, 0, tzinfo=timezone.utc)
    return lambda: inicio + timedelta(seconds=next(contador))


@pytest.fixture
def banco(tmp_path):
    conexao = conectar(tmp_path / "teste.db")
    yield conexao
    conexao.close()


def rodar(banco, relogio, duracao_s=5, pingar=ping_falso):
    return coletar(
        CONFIG, banco, duracao_s, "Wi-Fi",
        pingar=pingar, relogio=relogio.relogio, dormir=relogio.dormir, agora=agora_falso(),
    )


def test_uma_tentativa_por_destino_em_cada_horario(banco):
    resumo = rodar(banco, RelogioFalso())
    assert resumo.horarios_previstos == 5
    assert resumo.tentativas_gravadas == 15
    linhas = banco.execute("SELECT seq, COUNT(*) FROM tentativas GROUP BY seq ORDER BY seq").fetchall()
    assert linhas == [(1, 3), (2, 3), (3, 3), (4, 3), (5, 3)]


def test_sessao_e_encerrada(banco):
    resumo = rodar(banco, RelogioFalso())
    fim = banco.execute("SELECT fim_utc FROM sessoes WHERE id = ?", (resumo.sessao_id,)).fetchone()[0]
    assert fim is not None


def test_atraso_do_sleep_nao_se_acumula(banco):
    # Cada espera passa 50 ms do pedido. Com sleep(1) em sequência, em 60 s
    # o atraso chegaria a 3 s. Com horários fixos, fica limitado a 50 ms.
    relogio = RelogioFalso(excesso_por_espera=0.050)
    resumo = rodar(banco, relogio, duracao_s=60)
    assert resumo.horarios_pulados == 0
    assert resumo.maior_atraso_s == pytest.approx(0.050)


def test_suspensao_vira_lacuna_e_nao_perda(banco):
    # O notebook "dorme" 4 s durante a espera do horário 3. Os horários que
    # passaram enquanto ele dormia são pulados e não viram perda de pacote.
    relogio = RelogioFalso(suspensao=(2, 4.0))
    resumo = rodar(banco, relogio, duracao_s=10)
    seqs = [linha[0] for linha in banco.execute("SELECT DISTINCT seq FROM tentativas ORDER BY seq")]
    assert seqs == [1, 2, 3, 7, 8, 9, 10]
    assert resumo.horarios_pulados == 3
    assert resumo.maior_atraso_s == pytest.approx(4.0)
    perdas = banco.execute("SELECT COUNT(*) FROM tentativas WHERE status != 'resposta'").fetchone()[0]
    assert perdas == 0


def test_ctrl_c_grava_o_que_ja_foi_medido_e_fecha_a_sessao(banco):
    # Ctrl+C durante a espera do horário 4: os horários 1 a 3 já foram enviados.
    relogio = RelogioFalso(ctrl_c_na_espera=3)
    with pytest.raises(KeyboardInterrupt):
        rodar(banco, relogio, duracao_s=10)
    assert banco.execute("SELECT COUNT(*) FROM tentativas").fetchone()[0] == 9
    assert banco.execute("SELECT fim_utc FROM sessoes").fetchone()[0] is not None