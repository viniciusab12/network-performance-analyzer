"""Detecção de degradação por janelas deslizantes.

Uma janela cobre 60 horários seguidos (60 s) e anda de 10 em 10. Em cada
janela, por destino, calculamos a mediana do RTT, a perda e a variação de RTT.
Avaliar janelas, e não tentativas isoladas, evita que um pico de 1 s vire alerta.
"""

import math
from dataclasses import dataclass

import pandas as pd

from npa.analysis.metricas import STATUS_DE_PERDA
from npa.config import ConfigAlertas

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


# --- Classificação das janelas ----------------------------------------------

NORMAL, ATENCAO, DEGRADADO = 0, 1, 2
NOMES_SEVERIDADE = {NORMAL: "Normal", ATENCAO: "Atenção", DEGRADADO: "Degradado"}


@dataclass(frozen=True)
class Limites:
    """Limites de um destino. O RTT é avaliado em relação à referência do próprio destino."""

    referencia_ms: float              # mediana típica do destino, vinda da calibração
    margem_atencao_ms: float = 3.0    # mediana da janela acima de referência + margem
    margem_degradado_ms: float = 10.0
    perda_atencao_pct: float = 2.0
    perda_degradado_pct: float = 5.0
    variacao_atencao_ms: float = 15.0
    variacao_degradado_ms: float = 30.0


def _nivel(valor: float, atencao: float, degradado: float) -> int:
    """NORMAL, ATENCAO ou DEGRADADO. Valor vazio (NaN) não dispara nada."""
    if pd.isna(valor):
        return NORMAL
    if valor > degradado:
        return DEGRADADO
    if valor > atencao:
        return ATENCAO
    return NORMAL


def classificar_janelas(tabela_janelas: pd.DataFrame, limites: dict[str, Limites]) -> pd.DataFrame:
    """Acrescenta severidade (0, 1 ou 2) e motivos (indicadores que passaram do limite).

    A severidade da janela é a pior entre RTT, perda e variação de RTT.
    """
    faltando = set(tabela_janelas["destino"]) - set(limites)
    if faltando:
        raise KeyError(f"Sem limites configurados para: {', '.join(sorted(faltando))}")

    severidades, motivos = [], []
    for linha in tabela_janelas.itertuples(index=False):
        lim = limites[linha.destino]
        niveis = {
            "RTT": _nivel(
                linha.mediana_ms,
                lim.referencia_ms + lim.margem_atencao_ms,
                lim.referencia_ms + lim.margem_degradado_ms,
            ),
            "perda": _nivel(linha.perda_pct, lim.perda_atencao_pct, lim.perda_degradado_pct),
            "variação": _nivel(linha.variacao_media_ms, lim.variacao_atencao_ms, lim.variacao_degradado_ms),
        }
        severidades.append(max(niveis.values()))
        motivos.append(", ".join(nome for nome, nivel in niveis.items() if nivel > NORMAL))
    return tabela_janelas.assign(severidade=severidades, motivos=motivos)


# --- Eventos com histerese --------------------------------------------------

JANELAS_PARA_ABRIR = 3
JANELAS_PARA_FECHAR = 3


def eventos(
    classificadas: pd.DataFrame,
    passo: int = PASSO_JANELA,
    intervalo_s: float = 1.0,
    janelas_para_abrir: int = JANELAS_PARA_ABRIR,
    janelas_para_fechar: int = JANELAS_PARA_FECHAR,
) -> pd.DataFrame:
    """Agrupa janelas ruins em eventos de degradação, com histerese.

    Um evento abre depois de janelas_para_abrir janelas seguidas em Atenção ou
    pior, e fecha depois de janelas_para_fechar janelas Normais seguidas.
    Uma janela faltando (lacuna) encerra o evento em andamento.
    O evento vai do início da primeira janela ruim ao fim da última.
    """
    encontrados = []

    def registrar(ruins, destino, sessao_id):
        primeira, ultima = ruins[0], ruins[-1]
        encontrados.append(
            {
                "destino": destino,
                "sessao_id": sessao_id,
                "inicio_utc": primeira.inicio_utc,
                "seq_inicio": primeira.seq_inicio,
                "seq_fim": ultima.seq_fim,
                "duracao_s": (ultima.seq_fim - primeira.seq_inicio + 1) * intervalo_s,
                "janelas": len(ruins),
                "severidade_max": max(j.severidade for j in ruins),
                "pior_mediana_ms": max(j.mediana_ms for j in ruins),
                "pior_perda_pct": max(j.perda_pct for j in ruins),
                "motivos": ", ".join(dict.fromkeys(m for j in ruins for m in j.motivos.split(", ") if m)),
            }
        )

    for (destino, sessao_id), grupo in classificadas.groupby(["destino", "sessao_id"], sort=False):
        candidatas = []   # janelas ruins seguidas, antes de o evento abrir
        ruins = []        # janelas ruins do evento aberto
        normais = 0       # janelas Normais seguidas dentro do evento aberto
        anterior = None
        for janela in grupo.sort_values("seq_inicio").itertuples(index=False):
            if anterior is not None and janela.seq_inicio != anterior + passo:
                # Lacuna: o que vinha antes não continua.
                if ruins:
                    registrar(ruins, destino, sessao_id)
                candidatas, ruins, normais = [], [], 0
            anterior = janela.seq_inicio

            if ruins:  # evento aberto
                if janela.severidade > NORMAL:
                    ruins.append(janela)
                    normais = 0
                else:
                    normais += 1
                    if normais >= janelas_para_fechar:
                        registrar(ruins, destino, sessao_id)
                        ruins, normais = [], 0
            elif janela.severidade > NORMAL:
                candidatas.append(janela)
                if len(candidatas) >= janelas_para_abrir:
                    ruins, candidatas = candidatas, []
            else:
                candidatas = []
        if ruins:  # evento ainda aberto no fim da sessão
            registrar(ruins, destino, sessao_id)

    colunas = [
        "destino", "sessao_id", "inicio_utc", "seq_inicio", "seq_fim", "duracao_s", "janelas",
        "severidade_max", "pior_mediana_ms", "pior_perda_pct", "motivos",
    ]
    return pd.DataFrame(encontrados, columns=colunas)


# --- Localização provável da falha ------------------------------------------

REDE_LOCAL = "Rede local"
ACESSO = "Acesso ou operadora"
DESTINO = "Destino ou rota até ele"
ACESSO_OU_DESTINO = "Acesso, operadora ou destino"
GATEWAY_ICMP = "Gateway (prioridade baixa ao ICMP)"


def _localizar(gateway: int | None, externos: dict[str, int]) -> str | None:
    """Regra de comparação entre o gateway e os destinos externos numa janela."""
    if gateway is None or not externos:
        return None
    ruins = [nome for nome, sev in externos.items() if sev > NORMAL]
    if gateway > NORMAL:
        # Se o próprio gateway piorou, o problema está antes dele.
        return REDE_LOCAL if ruins else GATEWAY_ICMP
    if not ruins:
        return None
    if len(externos) == 1:
        return ACESSO_OU_DESTINO   # com um só externo, não dá para separar os casos
    if len(ruins) == len(externos):
        return ACESSO
    return f"{DESTINO}: {', '.join(ruins)}"


def localizar_janelas(classificadas: pd.DataFrame, papeis: dict[str, str]) -> pd.DataFrame:
    """Uma linha por janela (sessão e seq_inicio) com a localização provável.

    papeis diz se cada destino é "gateway" ou "externo". Janelas em que todos
    estão normais, ou sem o gateway, ficam com localização vazia (None).
    """
    linhas = []
    for (sessao_id, seq_inicio), grupo in classificadas.groupby(["sessao_id", "seq_inicio"], sort=True):
        gateway, externos = None, {}
        for janela in grupo.itertuples(index=False):
            if papeis.get(janela.destino) == "gateway":
                gateway = janela.severidade
            else:
                externos[janela.destino] = janela.severidade
        linhas.append(
            {"sessao_id": sessao_id, "seq_inicio": seq_inicio, "localizacao": _localizar(gateway, externos)}
        )
    return pd.DataFrame(linhas, columns=["sessao_id", "seq_inicio", "localizacao"])


def localizar_eventos(lista_eventos: pd.DataFrame, localizacoes: pd.DataFrame, passo: int = PASSO_JANELA) -> pd.DataFrame:
    """Acrescenta a cada evento a localização mais frequente entre as janelas dele.

    A coluna localizacao_pct diz em quantas janelas do evento essa localização
    apareceu: um valor baixo indica que a origem mudou durante o evento.
    """
    principais, percentuais = [], []
    for evento in lista_eventos.itertuples(index=False):
        # Janelas que começam dentro do evento (a última começa em seq_fim - largura + 1).
        dentro = localizacoes[
            (localizacoes["sessao_id"] == evento.sessao_id)
            & (localizacoes["seq_inicio"] >= evento.seq_inicio)
            & (localizacoes["seq_inicio"] <= evento.seq_fim - LARGURA_JANELA + 1)
        ]["localizacao"].dropna()
        if dentro.empty:
            principais.append(None)
            percentuais.append(float("nan"))
            continue
        contagem = dentro.value_counts()
        principais.append(contagem.index[0])
        percentuais.append(100 * contagem.iloc[0] / len(dentro))
    return lista_eventos.assign(localizacao=principais, localizacao_pct=percentuais)


# --- Montagem completa a partir da configuração ------------------------------


def montar_limites(
    tentativas: pd.DataFrame,
    alertas: ConfigAlertas,
    referencias: dict[str, float] | None = None,
) -> dict[str, Limites]:
    """Limites de cada destino presente nos dados.

    A referência de RTT vem da configuração quando informada (calibração da rede).
    Sem ela, usa a mediana do próprio destino nos dados analisados: assim os
    alertas mostram desvios em relação ao comportamento típico da sessão.
    """
    referencias = referencias or {}
    medianas = tentativas[tentativas["sucesso"]].groupby("destino")["rtt_ms"].median()
    limites = {}
    for destino in tentativas["destino"].unique():
        referencia = referencias.get(destino, medianas.get(destino, math.nan))
        limites[destino] = Limites(
            referencia_ms=float(referencia),
            margem_atencao_ms=alertas.margem_atencao_ms,
            margem_degradado_ms=alertas.margem_degradado_ms,
            perda_atencao_pct=alertas.perda_atencao_pct,
            perda_degradado_pct=alertas.perda_degradado_pct,
            variacao_atencao_ms=alertas.variacao_atencao_ms,
            variacao_degradado_ms=alertas.variacao_degradado_ms,
        )
    return limites


def detectar_eventos(
    tentativas: pd.DataFrame,
    alertas: ConfigAlertas,
    referencias: dict[str, float] | None = None,
    intervalo_s: float = 1.0,
) -> pd.DataFrame:
    """Janelas, classificação, eventos com histerese e localização, numa chamada só."""
    papeis = dict(zip(tentativas["destino"], tentativas["papel"]))
    classificadas = classificar_janelas(janelas(tentativas), montar_limites(tentativas, alertas, referencias))
    lista = eventos(classificadas, intervalo_s=intervalo_s)
    return localizar_eventos(lista, localizar_janelas(classificadas, papeis))