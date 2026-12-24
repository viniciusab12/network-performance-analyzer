"""Dashboard do Network Performance Analyzer.

Uso: streamlit run dashboard/app.py
O arquivo de configuração pode ser trocado pela variável de ambiente NPA_CONFIG.
"""

import os
import sqlite3
from datetime import timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import plotly.express as px
import streamlit as st

from npa.analysis.alertas import NOMES_SEVERIDADE, detectar_eventos
from npa.analysis.dados import carregar_tentativas, filtrar_tentativas, listar_sessoes
from npa.analysis.resumo import horarios_sem_medicao, resumo_por_destino
from npa.config import ErroDeConfiguracao, carregar
from npa.relatorio import LINHAS, formatar

FUSO = ZoneInfo("America/Sao_Paulo")

st.set_page_config(page_title="Network Performance Analyzer", layout="wide")


def consultar(caminho: str, funcao, *argumentos):
    """Abre o banco só para leitura da consulta e fecha em seguida."""
    conexao = sqlite3.connect(caminho)
    try:
        return funcao(conexao, *argumentos)
    finally:
        conexao.close()


# O cache evita reler o banco a cada clique; ttl=30 relê depois de 30 s.
@st.cache_data(ttl=30)
def ler_sessoes(caminho: str) -> pd.DataFrame:
    return consultar(caminho, listar_sessoes)


@st.cache_data(ttl=30)
def ler_tentativas(caminho: str, sessao_id: int) -> pd.DataFrame:
    return consultar(caminho, carregar_tentativas, sessao_id)


def hora_local(momento) -> str:
    if pd.isna(momento):
        return "não encerrada"
    return momento.tz_convert(FUSO).strftime("%d/%m/%Y %H:%M:%S")


def descrever_sessao(linha) -> str:
    duracao = "em andamento" if pd.isna(linha.duracao_min) else f"{linha.duracao_min:.0f} min"
    inicio = linha.inicio_utc.tz_convert(FUSO).strftime("%d/%m %H:%M")
    return f"Sessão {linha.sessao_id} · {inicio} · {linha.interface} · {duracao}"


# --- Configuração e banco ---------------------------------------------------

try:
    config = carregar(os.environ.get("NPA_CONFIG", "config.toml"))
except ErroDeConfiguracao as erro:
    st.error(f"Erro na configuração: {erro}")
    st.stop()

caminho_banco = str(config.arquivo_banco)
if not config.arquivo_banco.exists():
    st.error(f"Banco não encontrado: {caminho_banco}. Rode uma coleta primeiro.")
    st.stop()

sessoes = ler_sessoes(caminho_banco)
if sessoes.empty:
    st.info("Nenhuma sessão gravada ainda.")
    st.stop()

# --- Barra lateral: escolha da sessão ---------------------------------------

st.sidebar.header("Filtros")
rotulos = {linha.sessao_id: descrever_sessao(linha) for linha in sessoes.itertuples()}
sessao_id = st.sidebar.selectbox("Sessão", options=list(rotulos), format_func=rotulos.get)
sessao = sessoes.set_index("sessao_id").loc[sessao_id]

tentativas = ler_tentativas(caminho_banco, sessao_id)
if tentativas.empty:
    st.warning("Esta sessão não tem tentativas gravadas.")
    st.stop()

# Filtro por destino.
todos_destinos = list(dict.fromkeys(tentativas["destino"]))
destinos = st.sidebar.multiselect("Destinos", options=todos_destinos, default=todos_destinos)
if not destinos:
    st.warning("Escolha pelo menos um destino.")
    st.stop()

# Filtro por período, em horário de Brasília. O slider trabalha com horário sem fuso.
locais = tentativas["horario_utc"].dt.tz_convert(FUSO).dt.tz_localize(None)
primeiro, ultimo = locais.min().to_pydatetime(), locais.max().to_pydatetime()
if ultimo > primeiro:
    periodo = st.sidebar.slider(
        "Período (horário de Brasília)",
        min_value=primeiro,
        max_value=ultimo,
        value=(primeiro, ultimo),
        step=timedelta(seconds=10),
        format="HH:mm:ss",
    )
    inicio, fim = (pd.Timestamp(p).tz_localize(FUSO) for p in periodo)
else:
    inicio = fim = None

escala_log = st.sidebar.checkbox("Escala logarítmica no RTT", value=False)

filtradas = filtrar_tentativas(tentativas, destinos, inicio, fim)
if filtradas.empty:
    st.warning("Nenhuma tentativa no período escolhido.")
    st.stop()

resumo = resumo_por_destino(filtradas, config.intervalo_s)

# --- Cabeçalho ---------------------------------------------------------------

st.title("Network Performance Analyzer")
st.caption(
    f"Sessão {sessao_id} · {sessao.interface} · "
    f"{hora_local(sessao.inicio_utc)} a {hora_local(sessao.fim_utc)} (horário de Brasília)"
)
if sessao.observacoes:
    st.caption(f"Observações: {sessao.observacoes}")

lacunas = horarios_sem_medicao(filtradas)
if lacunas:
    st.warning(f"{lacunas} horários sem medição (lacunas de coleta) nesta sessão.")

# --- Visão geral: um cartão por destino --------------------------------------

st.subheader("Visão geral")
colunas = st.columns(len(resumo))
for coluna, (destino, linha) in zip(colunas, resumo.iterrows()):
    with coluna:
        st.markdown(f"**{destino}**")
        st.metric("Mediana do RTT", f"{formatar(linha['mediana_ms'], 1)} ms")
        st.metric("P95 do RTT", f"{formatar(linha['p95_ms'], 1)} ms")
        st.metric(
            "Perda",
            f"{formatar(linha['perda_pct'], 2)} %",
            help=f"Limite superior com 95% de confiança: {formatar(linha['perda_max_95_pct'], 2)} %",
        )
        st.metric("Disponibilidade", f"{formatar(linha['disponibilidade_pct'], 2)} %")

# --- Eventos de degradação ---------------------------------------------------

st.subheader("Eventos de degradação")
# Os eventos são detectados na sessão inteira, com todos os destinos: a referência
# de cada destino e a comparação com o gateway não podem depender dos filtros.
# Os filtros só escolhem quais eventos mostrar.
todos_eventos = detectar_eventos(tentativas, config.alertas, config.referencias(), config.intervalo_s)
visiveis = todos_eventos[todos_eventos["destino"].isin(destinos)]
if inicio is not None and not visiveis.empty:
    # Mostra o evento se ele tiver qualquer trecho dentro do período escolhido.
    fim_eventos = visiveis["inicio_utc"] + pd.to_timedelta(visiveis["duracao_s"], unit="s")
    visiveis = visiveis[(fim_eventos >= inicio) & (visiveis["inicio_utc"] <= fim)]
if visiveis.empty:
    st.success("Nenhum evento de degradação no período e nos destinos escolhidos.")
else:
    st.dataframe(
        pd.DataFrame(
            {
                "Início": visiveis["inicio_utc"].dt.tz_convert(FUSO).dt.strftime("%H:%M:%S"),
                "Destino": visiveis["destino"],
                "Duração (s)": visiveis["duracao_s"].astype(int),
                "Severidade": visiveis["severidade_max"].map(NOMES_SEVERIDADE),
                "Pior mediana (ms)": [formatar(v, 1) for v in visiveis["pior_mediana_ms"]],
                "Motivos": visiveis["motivos"],
                "Localização provável": [
                    "-" if pd.isna(local) else f"{local} ({pct:.0f}% das janelas)"
                    for local, pct in zip(visiveis["localizacao"], visiveis["localizacao_pct"])
                ],
            }
        ),
        hide_index=True,
    )
st.caption(
    "Janelas de 60 s; um evento abre após 3 janelas seguidas fora do normal e fecha após 3 normais. "
    "A localização compara o gateway com os destinos externos. Limites em [alertas] do config.toml; "
    "detalhes em docs/calibracao.md."
)
# --- Gráficos ------------------------------------------------------------------

grafico = filtradas.assign(horario=filtradas["horario_utc"].dt.tz_convert(FUSO))

st.subheader("RTT ao longo do tempo")
# As perdas ficam com RTT vazio e interrompem a linha, em vez de ligar os pontos vizinhos.
figura = px.line(
    grafico,
    x="horario",
    y="rtt_ms",
    color="destino",
    facet_row="destino",
    log_y=escala_log,
    height=220 * len(destinos),
    labels={"horario": "Horário (Brasília)", "rtt_ms": "RTT (ms)", "destino": "Destino"},
)
# Um painel por destino, com o mesmo eixo de tempo: picos simultâneos ficam alinhados na vertical.
figura.for_each_annotation(lambda a: a.update(text=a.text.split("=")[-1]))
figura.update_yaxes(matches=None, title_text="RTT (ms)")
figura.update_traces(line_width=1)
figura.update_layout(hovermode="x unified", showlegend=False, margin_t=30)
st.plotly_chart(figura)
st.caption(
    "Arraste sobre o gráfico para ampliar um trecho; clique duas vezes para voltar. "
    "Picos que aparecem ao mesmo tempo no gateway e nos destinos externos indicam atraso antes do roteador."
)

st.subheader("Perdas ao longo do tempo")
falhas = grafico[grafico["status"].isin(["tempo_esgotado", "inacessivel"])]
if falhas.empty:
    st.info("Nenhuma perda no período e nos destinos escolhidos.")
else:
    pontos = px.scatter(
        falhas,
        x="horario",
        y="destino",
        color="status",
        labels={"horario": "Horário (Brasília)", "destino": "Destino", "status": "Status"},
    )
    pontos.update_traces(marker_symbol="x", marker_size=8)
    st.plotly_chart(pontos)

# --- Tabela completa ----------------------------------------------------------

st.subheader("Todas as métricas")
itens = [(rotulo.strip(), coluna, casas) for rotulo, coluna, casas in LINHAS if coluna]
tabela = pd.DataFrame(
    {destino: [formatar(resumo.loc[destino, c], k) for _, c, k in itens] for destino in resumo.index},
    index=[rotulo for rotulo, _, _ in itens],
)
st.dataframe(tabela)
st.caption("Definições em docs/metricas.md. \"-\" indica amostra insuficiente para o percentil.")