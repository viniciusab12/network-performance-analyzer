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

# --- Perda de pacotes -------------------------------------------------------

STATUS_DE_PERDA = ("tempo_esgotado", "inacessivel")
Z_95 = 1.96


def limite_superior_wilson(perdidas: int, enviadas: int, z: float = Z_95) -> float:
    """Limite superior do intervalo de Wilson (95%) para a proporção de perda."""
    if enviadas == 0:
        return math.nan
    p = perdidas / enviadas
    z2 = z * z
    centro = p + z2 / (2 * enviadas)
    margem = z * math.sqrt(p * (1 - p) / enviadas + z2 / (4 * enviadas**2))
    return (centro + margem) / (1 + z2 / enviadas)


def perda(tentativas: pd.DataFrame) -> pd.DataFrame:
    """Perda por destino.

    Tentativas com status "erro" (falha local, o ping não rodou) ficam fora da
    conta e são contadas à parte. Colunas: enviadas, perdidas, erros, perda_pct
    e perda_max_95_pct (limite superior de Wilson com 95% de confiança).
    """
    linhas = []
    for destino, grupo in tentativas.groupby("destino", sort=False):
        erros = int((grupo["status"] == "erro").sum())
        medidas = grupo[grupo["status"] != "erro"]
        enviadas = len(medidas)
        perdidas = int(medidas["status"].isin(STATUS_DE_PERDA).sum())
        linhas.append(
            {
                "destino": destino,
                "enviadas": enviadas,
                "perdidas": perdidas,
                "erros": erros,
                "perda_pct": 100 * perdidas / enviadas if enviadas else math.nan,
                "perda_max_95_pct": 100 * limite_superior_wilson(perdidas, enviadas),
            }
        )
    return pd.DataFrame(linhas).set_index("destino")


# --- Variação de RTT --------------------------------------------------------


def variacao_rtt(tentativas: pd.DataFrame) -> pd.DataFrame:
    """Média de |RTT(i) - RTT(i-1)| entre respostas de tentativas consecutivas.

    Só entram pares de tentativas vizinhas (seq e seq + 1) da mesma sessão,
    as duas com resposta. Um par separado por uma perda ou por uma lacuna
    não entra, porque o intervalo entre eles não seria mais de 1 s.
    Não é o jitter da RFC 3550, que usa atraso em um sentido e suavização.
    """
    linhas = []
    for destino, grupo in tentativas.groupby("destino", sort=False):
        diferencas = []
        for _, sessao in grupo.groupby("sessao_id"):
            ordenada = sessao.sort_values("seq")
            dif = ordenada["rtt_ms"].diff().abs()          # NaN se algum lado foi perda
            vizinhas = ordenada["seq"].diff() == 1
            diferencas.append(dif[vizinhas].dropna())
        todas = pd.concat(diferencas)
        linhas.append(
            {
                "destino": destino,
                "pares": len(todas),
                "variacao_media_ms": todas.mean() if len(todas) else math.nan,
            }
        )
    return pd.DataFrame(linhas).set_index("destino")

# --- Disponibilidade observada ----------------------------------------------

MINIMO_FALHAS_INTERRUPCAO = 10


def interrupcoes(
    tentativas: pd.DataFrame,
    intervalo_s: float = 1.0,
    minimo_falhas: int = MINIMO_FALHAS_INTERRUPCAO,
) -> pd.DataFrame:
    """Lista as interrupções: sequências de pelo menos minimo_falhas falhas seguidas.

    "Seguidas" quer dizer tentativas vizinhas (seq, seq + 1, ...) da mesma sessão.
    Uma resposta, uma lacuna de coleta ou um erro local encerra a sequência.
    A interrupção começa no horário da primeira falha e dura falhas x intervalo.
    """
    medidas = tentativas[tentativas["status"] != "erro"]
    encontradas = []

    def fechar(sequencia, destino, sessao_id):
        if len(sequencia) >= minimo_falhas:
            encontradas.append(
                {
                    "destino": destino,
                    "sessao_id": sessao_id,
                    "inicio_utc": sequencia[0].horario_utc,
                    "falhas": len(sequencia),
                    "duracao_s": len(sequencia) * intervalo_s,
                }
            )

    for (destino, sessao_id), grupo in medidas.groupby(["destino", "sessao_id"], sort=False):
        sequencia = []
        seq_anterior = None
        for linha in grupo.sort_values("seq").itertuples(index=False):
            vizinha = seq_anterior is not None and linha.seq == seq_anterior + 1
            if linha.status in STATUS_DE_PERDA:
                if not vizinha:
                    fechar(sequencia, destino, sessao_id)
                    sequencia = []
                sequencia.append(linha)
            else:
                fechar(sequencia, destino, sessao_id)
                sequencia = []
            seq_anterior = linha.seq
        fechar(sequencia, destino, sessao_id)

    colunas = ["destino", "sessao_id", "inicio_utc", "falhas", "duracao_s"]
    return pd.DataFrame(encontradas, columns=colunas)


def disponibilidade(
    tentativas: pd.DataFrame,
    intervalo_s: float = 1.0,
    minimo_falhas: int = MINIMO_FALHAS_INTERRUPCAO,
) -> pd.DataFrame:
    """Percentual do tempo observado em que o destino não estava interrompido.

    O tempo observado conta só as tentativas medidas: lacunas de coleta e
    erros locais ficam fora, porque nesses momentos a rede não foi medida.
    """
    lista = interrupcoes(tentativas, intervalo_s, minimo_falhas)
    medidas = tentativas[tentativas["status"] != "erro"]
    linhas = []
    for destino, grupo in medidas.groupby("destino", sort=False):
        observado_s = len(grupo) * intervalo_s
        do_destino = lista[lista["destino"] == destino]
        indisponivel_s = do_destino["duracao_s"].sum()
        linhas.append(
            {
                "destino": destino,
                "observado_s": observado_s,
                "interrupcoes": len(do_destino),
                "indisponivel_s": indisponivel_s,
                "disponibilidade_pct": 100 * (1 - indisponivel_s / observado_s),
            }
        )
    return pd.DataFrame(linhas).set_index("destino")