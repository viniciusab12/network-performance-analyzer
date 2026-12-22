"""Converte a saída do comando ping do Windows em tentativas estruturadas.

Cada linha de tentativa vira um objeto Tentativa. Cabeçalho, estatísticas
e linhas vazias são ignorados, porque o projeto calcula as próprias
estatísticas: o Windows conta "Host de destino inacessível" como recebido.
"""

import re
from dataclasses import dataclass
from enum import Enum

# O ping do Windows em português grava na página de código 850, não em UTF-8.
CODIFICACAO_PING = "cp850"

# "tempo<1ms": o valor real está entre 0 e 1 ms; o ponto médio erra no máximo 0,5 ms.
RTT_ABAIXO_DA_RESOLUCAO_MS = 0.5

# Captura "tempo=21ms", "tempo<1ms", "time=14ms" e "time<1ms".
# Grupo 1: o sinal (= ou <). Grupo 2: o número de milissegundos.
_RE_RTT = re.compile(r"(?:tempo|time)\s*([=<])\s*(\d+)\s*ms", re.IGNORECASE)

# A presença de TTL= prova que chegou um Echo Reply de verdade.
_RE_TTL = re.compile(r"TTL=(\d+)", re.IGNORECASE)

_MARCAS_TEMPO_ESGOTADO = ("esgotado o tempo limite", "request timed out")
_MARCAS_INACESSIVEL = ("inacessível", "unreachable")


class Status(Enum):
    """Resultado possível de uma tentativa de ping."""

    RESPOSTA = "resposta"
    TEMPO_ESGOTADO = "tempo_esgotado"
    INACESSIVEL = "inacessivel"
        # Falha local: o ping não rodou ou a saída não tinha uma tentativa reconhecível.
    ERRO = "erro"


@dataclass(frozen=True)
class Tentativa:
    """Uma tentativa de ping já interpretada."""

    status: Status
    rtt_ms: float | None = None
    ttl: int | None = None
    abaixo_resolucao: bool = False

    @property
    def sucesso(self) -> bool:
        """Só conta como sucesso quando chegou um Echo Reply."""
        return self.status is Status.RESPOSTA


def decodificar(dados: bytes) -> str:
    """Converte os bytes gravados pelo ping em texto."""
    return dados.decode(CODIFICACAO_PING)


def interpretar_linha(linha: str) -> Tentativa | None:
    """Interpreta uma linha. Devolve None se ela não for uma tentativa."""
    texto = linha.strip()
    minusculo = texto.lower()

    # O sucesso é decidido pelo TTL, e não pelo começo "Resposta de",
    # que também aparece em "Host de destino inacessível".
    ttl = _RE_TTL.search(texto)
    if ttl:
        rtt = _RE_RTT.search(texto)
        if rtt is None:
            return None
        abaixo = rtt.group(1) == "<"
        valor = RTT_ABAIXO_DA_RESOLUCAO_MS if abaixo else float(rtt.group(2))
        return Tentativa(Status.RESPOSTA, valor, int(ttl.group(1)), abaixo)

    if any(marca in minusculo for marca in _MARCAS_TEMPO_ESGOTADO):
        return Tentativa(Status.TEMPO_ESGOTADO)

    if any(marca in minusculo for marca in _MARCAS_INACESSIVEL):
        return Tentativa(Status.INACESSIVEL)

    return None


def interpretar_saida(texto: str) -> list[Tentativa]:
    """Interpreta a saída completa e devolve só as linhas de tentativa."""
    tentativas = []
    for linha in texto.splitlines():
        tentativa = interpretar_linha(linha)
        if tentativa is not None:
            tentativas.append(tentativa)
    return tentativas
