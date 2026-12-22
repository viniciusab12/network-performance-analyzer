"""Dashboard do Network Performance Analyzer.

Uso: streamlit run dashboard/app.py
O arquivo de configuração pode ser trocado pela variável de ambiente NPA_CONFIG.
"""

import os
import sqlite3
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

from npa.analysis.dados import carregar_tentativas, listar_sessoes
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

resumo = resumo_por_destino(tentativas, config.intervalo_s)

# --- Cabeçalho ---------------------------------------------------------------

st.title("Network Performance Analyzer")
st.caption(
    f"Sessão {sessao_id} · {sessao.interface} · "
    f"{hora_local(sessao.inicio_utc)} a {hora_local(sessao.fim_utc)} (horário de Brasília)"
)
if sessao.observacoes:
    st.caption(f"Observações: {sessao.observacoes}")

lacunas = horarios_sem_medicao(tentativas)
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

# --- Tabela completa ----------------------------------------------------------

st.subheader("Todas as métricas")
itens = [(rotulo.strip(), coluna, casas) for rotulo, coluna, casas in LINHAS if coluna]
tabela = pd.DataFrame(
    {destino: [formatar(resumo.loc[destino, c], k) for _, c, k in itens] for destino in resumo.index},
    index=[rotulo for rotulo, _, _ in itens],
)
st.dataframe(tabela)
st.caption("Definições em docs/metricas.md. \"-\" indica amostra insuficiente para o percentil.")