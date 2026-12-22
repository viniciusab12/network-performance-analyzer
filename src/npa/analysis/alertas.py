"""Detecção de degradação por janelas deslizantes.

Uma janela cobre 60 horários seguidos (60 s) e anda de 10 em 10. Em cada
janela, por destino, calculamos a mediana do RTT, a perda e a variação de RTT.
Avaliar janelas, e não tentativas isoladas, evita que um pico de 1 s vire alerta.
"""

import pandas as pd

from npa.analysis.metricas import STATUS_DE_PERDA

LARGURA_JANELA = 60   # horários (com intervalo de 1 s, 60 s)
PASSO_JANELA = 10     # horários entre o início de uma janela e o da seguinte
MINIMO_MEDIDAS = 30   # janelas com menos tentativas medidas são descartadas


def janelas(
    tentativas: pd.DataFrame,
    largura: int = LARGURA_JANELA,
    passo: int = PASSO_JANELA,
    minimo_medidas: int = MINIMO_MEDIDAS,
) -> pd.DataFrame:
    """Uma linha por janela, por destino e sessão.

    Colunas: destino, sessao_id, seq_inicio, seq_fim, inicio_utc, medidas,
    perdidas, perda_pct, mediana_ms e variacao_media_ms.
    Janelas com menos de minimo_medidas tentativas medidas (por lacunas ou
    erros locais) ficam de fora: há pouca informação para avaliar a rede.
    """
    medidas = tentativas[tentativas["status"] != "erro"]
    linhas = []
    for (destino, sessao_id), grupo in medidas.groupby(["destino", "sessao_id"], sort=False):
        ordenado = grupo.sort_values("seq")
        # Diferença para a tentativa anterior, só quando ela é a vizinha imediata.
        dif = ordenado["rtt_ms"].diff().abs().where(ordenado["seq"].diff() == 1)
        ordenado = ordenado.assign(dif=dif)

        primeiro, ultimo = int(ordenado["seq"].min()), int(ordenado["seq"].max())
        for inicio in range(primeiro, ultimo - largura + 2, passo):
            fim = inicio + largura - 1
            janela = ordenado[(ordenado["seq"] >= inicio) & (ordenado["seq"] <= fim)]
            if len(janela) < minimo_medidas:
                continue
            perdidas = int(janela["status"].isin(STATUS_DE_PERDA).sum())
            linhas.append(
                {
                    "destino": destino,
                    "sessao_id": sessao_id,
                    "seq_inicio": inicio,
                    "seq_fim": fim,
                    "inicio_utc": janela["horario_utc"].iloc[0],
                    "medidas": len(janela),
                    "perdidas": perdidas,
                    "perda_pct": 100 * perdidas / len(janela),
                    "mediana_ms": janela["rtt_ms"].median(),
                    # Pares cuja tentativa anterior está fora da janela não entram.
                    "variacao_media_ms": janela.loc[janela["seq"] > inicio, "dif"].mean(),
                }
            )
    colunas = [
        "destino", "sessao_id", "seq_inicio", "seq_fim", "inicio_utc",
        "medidas", "perdidas", "perda_pct", "mediana_ms", "variacao_media_ms",
    ]
    return pd.DataFrame(linhas, columns=colunas)