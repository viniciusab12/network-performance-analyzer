"""Testes da execução do ping, sem usar a rede.

As saídas abaixo são linhas copiadas das capturas reais de tests/fixtures,
no formato de um ping com uma única tentativa (-n 1).
"""

import subprocess

import pytest

from npa.collectors.ping_collector import executar_ping, montar_comando
from npa.collectors.ping_parser import Status


def executor_falso(saida: str, chamadas: list | None = None):
    """Cria uma função que finge ser o subprocess.run e devolve a saída dada."""

    def executar(comando, **opcoes):
        if chamadas is not None:
            chamadas.append((comando, opcoes))
        return subprocess.CompletedProcess(comando, 0, stdout=saida.encode("cp850"), stderr=b"")

    return executar


def test_comando_e_uma_lista_sem_shell():
    assert montar_comando("8.8.8.8", 1000) == ["ping", "-n", "1", "-w", "1000", "8.8.8.8"]


def test_comando_recusa_endereco_que_nao_e_ip():
    with pytest.raises(ValueError):
        montar_comando("8.8.8.8 & calc", 1000)


def test_resposta():
    saida = "\r\nDisparando 8.8.8.8 com 32 bytes de dados:\r\nResposta de 8.8.8.8: bytes=32 tempo=21ms TTL=102\r\n"
    tentativa = executar_ping("8.8.8.8", 1000, executor_falso(saida))
    assert tentativa.status is Status.RESPOSTA
    assert tentativa.rtt_ms == 21


def test_inacessivel():
    saida = "Resposta de 192.168.2.115: Host de destino inacessível.\r\n"
    tentativa = executar_ping("192.168.2.250", 1000, executor_falso(saida))
    assert tentativa.status is Status.INACESSIVEL


def test_repassa_o_prazo_com_folga_ao_subprocess():
    chamadas = []
    executar_ping("8.8.8.8", 1000, executor_falso("Esgotado o tempo limite do pedido.\r\n", chamadas))
    comando, opcoes = chamadas[0]
    assert opcoes["capture_output"] is True
    assert opcoes["timeout"] == 3.0
    assert "shell" not in opcoes


def test_saida_sem_tentativa_vira_erro():
    tentativa = executar_ping("8.8.8.8", 1000, executor_falso("Falha geral.\r\n"))
    assert tentativa.status is Status.ERRO
    assert not tentativa.sucesso


def test_processo_travado_vira_erro():
    def executar(comando, **opcoes):
        raise subprocess.TimeoutExpired(comando, opcoes["timeout"])

    assert executar_ping("8.8.8.8", 1000, executar).status is Status.ERRO