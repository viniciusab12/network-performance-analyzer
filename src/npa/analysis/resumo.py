"""Junta todas as métricas de uma sessão numa tabela por destino."""

import pandas as pd

from npa.analysis.metricas import disponibilidade, estatisticas_rtt, perda, variacao_rtt


def resumo_por_destino(tentativas: pd.DataFrame, intervalo_s: float = 1.0) -> pd.DataFrame:
    """Uma linha por destino, com RTT, perda, variação de RTT e disponibilidade."""
    partes = [
        perda(tentativas),
        estatisticas_rtt(tentativas),
        variacao_rtt(tentativas),
        disponibilidade(tentativas, intervalo_s),
    ]
    # join pelo índice (destino), mantendo a ordem da primeira tabela.
    tabela = partes[0]
    for parte in partes[1:]:
        tabela = tabela.join(parte, how="left")
    return tabela


def horarios_sem_medicao(tentativas: pd.DataFrame) -> int:
    """Horários entre o primeiro e o último seq que não têm nenhuma tentativa (lacunas)."""
    if tentativas.empty:
        return 0
    seqs = tentativas["seq"]
    return int(seqs.max() - seqs.min() + 1 - seqs.nunique())