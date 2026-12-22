"""Métricas de desempenho calculadas a partir das tentativas.

Percentil: método do posto mais próximo (nearest-rank). O percentil p é o
menor RTT observado tal que pelo menos p das respostas são menores ou iguais
a ele. O resultado é sempre um valor que de fato foi medido.

Amostras mínimas: um percentil p só é informado quando pelo menos 10
respostas ficam acima dele, ou seja, n * (1 - p) >= 10. Isso exige 200
respostas para o P95 e 1.000 para o P99. Com menos, o resultado é vazio.
"""

import math

import numpy as np
import pandas as pd

MINIMO_ACIMA_DO_PERCENTIL = 10


def percentil(valores, p: float, minimo_acima: int = MINIMO_ACIMA_DO_PERCENTIL) -> float | None:
    """Percentil p (entre 0 e 1) pelo posto mais próximo, ou None se faltar amostra."""
    dados = np.asarray(valores, dtype=float)
    dados = dados[~np.isnan(dados)]
    n = len(dados)
    if n == 0 or n * (1 - p) < minimo_acima:
        return None
    # Posto = ceil(p * n): a posição, contando de 1, na lista ordenada.
    # round(..., 9) evita que 0.95 * 200 = 190.00000000000003 vire posto 191.
    posto = max(1, math.ceil(round(p * n, 9)))
    return float(np.sort(dados)[posto - 1])


def estatisticas_rtt(tentativas: pd.DataFrame) -> pd.DataFrame:
    """Estatísticas de RTT por destino, só com as tentativas que tiveram resposta.

    Devolve uma linha por destino com: respostas, media_ms, mediana_ms,
    desvio_ms (desvio padrão amostral), min_ms, max_ms, p95_ms e p99_ms.
    """
    respostas = tentativas[tentativas["sucesso"]]
    linhas = []
    for destino, grupo in respostas.groupby("destino", sort=False):
        rtt = grupo["rtt_ms"]
        linhas.append(
            {
                "destino": destino,
                "respostas": len(rtt),
                "media_ms": rtt.mean(),
                "mediana_ms": rtt.median(),
                "desvio_ms": rtt.std(ddof=1),
                "min_ms": rtt.min(),
                "max_ms": rtt.max(),
                "p95_ms": percentil(rtt, 0.95),
                "p99_ms": percentil(rtt, 0.99),
            }
        )
    return pd.DataFrame(linhas).set_index("destino")