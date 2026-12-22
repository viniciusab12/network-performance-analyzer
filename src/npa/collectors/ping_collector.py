"""Executa uma tentativa de ping e devolve o resultado interpretado."""

import ipaddress
import subprocess

from npa.collectors.ping_parser import Status, Tentativa, decodificar, interpretar_saida

# Folga para o processo do ping abrir e fechar, além do prazo de resposta.
FOLGA_PROCESSO_S = 2.0


def montar_comando(endereco: str, timeout_ms: int) -> list[str]:
    """Monta o comando como lista de argumentos, sem passar por um shell."""
    # Segunda camada de proteção: a configuração já validou, mas o comando
    # nunca é montado com algo que não seja um IP.
    ipaddress.ip_address(endereco)
    return ["ping", "-n", "1", "-w", str(timeout_ms), endereco]


def executar_ping(endereco: str, timeout_ms: int, executar=subprocess.run) -> Tentativa:
    """Envia um único Echo Request e devolve a Tentativa correspondente.

    O parâmetro executar existe para os testes trocarem o subprocess.run
    por uma função falsa, sem depender da rede.
    """
    comando = montar_comando(endereco, timeout_ms)
    try:
        processo = executar(
            comando,
            capture_output=True,
            timeout=timeout_ms / 1000 + FOLGA_PROCESSO_S,
        )
    except (subprocess.TimeoutExpired, OSError):
        return Tentativa(Status.ERRO)

    tentativas = interpretar_saida(decodificar(processo.stdout))
    if len(tentativas) != 1:
        return Tentativa(Status.ERRO)
    return tentativas[0]