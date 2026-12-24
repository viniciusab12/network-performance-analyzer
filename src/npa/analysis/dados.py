"""Carrega as tentativas gravadas no SQLite em um DataFrame do Pandas."""

import sqlite3

import pandas as pd

CONSULTA = """
SELECT t.sessao_id,
       d.nome      AS destino,
       d.papel,
       t.horario_utc,
       t.seq,
       t.status,
       t.rtt_ms,
       t.abaixo_resolucao
FROM tentativas AS t
JOIN destinos AS d ON d.id = t.destino_id
"""


def carregar_tentativas(conexao: sqlite3.Connection, sessao_id: int | None = None) -> pd.DataFrame:
    """Devolve uma linha por tentativa, com o nome e o papel do destino.

    Colunas: sessao_id, destino, papel, horario_utc (data e hora em UTC),
    seq, status, rtt_ms (vazio nas perdas), abaixo_resolucao e sucesso.
    """
    sql = CONSULTA
    parametros: tuple = ()
    if sessao_id is not None:
        sql += " WHERE t.sessao_id = ?"
        parametros = (sessao_id,)
        # O gateway vem primeiro em cada horário: ele é a referência da comparação.
    sql += " ORDER BY t.horario_utc, CASE d.papel WHEN 'gateway' THEN 0 ELSE 1 END, d.id"

    tabela = pd.read_sql_query(sql, conexao, params=parametros)
    tabela["horario_utc"] = pd.to_datetime(tabela["horario_utc"], utc=True, format="ISO8601")
    tabela["abaixo_resolucao"] = tabela["abaixo_resolucao"].astype(bool)
    tabela["sucesso"] = tabela["status"] == "resposta"
    return tabela

def listar_sessoes(conexao: sqlite3.Connection) -> pd.DataFrame:
    """Uma linha por sessão, da mais recente para a mais antiga.

    Colunas: sessao_id, inicio_utc, fim_utc (vazio se a sessão não foi
    encerrada), interface, observacoes, tentativas e duracao_min.
    """
    sql = """
    SELECT s.id         AS sessao_id,
           s.inicio_utc,
           s.fim_utc,
           s.interface,
           s.observacoes,
           COUNT(t.id)  AS tentativas
    FROM sessoes AS s
    LEFT JOIN tentativas AS t ON t.sessao_id = s.id
    GROUP BY s.id
    ORDER BY s.inicio_utc DESC
    """
    tabela = pd.read_sql_query(sql, conexao)
    for coluna in ("inicio_utc", "fim_utc"):
        tabela[coluna] = pd.to_datetime(tabela[coluna], utc=True, format="ISO8601")
    tabela["duracao_min"] = (tabela["fim_utc"] - tabela["inicio_utc"]).dt.total_seconds() / 60
    return tabela

def filtrar_tentativas(
    tentativas: pd.DataFrame,
    destinos: list[str] | None = None,
    inicio: pd.Timestamp | None = None,
    fim: pd.Timestamp | None = None,
) -> pd.DataFrame:
    """Filtra por destino e por período. inicio e fim precisam ter fuso; ambos são incluídos."""
    filtro = pd.Series(True, index=tentativas.index)
    if destinos is not None:
        filtro &= tentativas["destino"].isin(destinos)
    if inicio is not None:
        filtro &= tentativas["horario_utc"] >= inicio
    if fim is not None:
        filtro &= tentativas["horario_utc"] <= fim
    return tentativas[filtro]