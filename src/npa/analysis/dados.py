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
    sql += " ORDER BY t.horario_utc, d.id"

    tabela = pd.read_sql_query(sql, conexao, params=parametros)
    tabela["horario_utc"] = pd.to_datetime(tabela["horario_utc"], utc=True, format="ISO8601")
    tabela["abaixo_resolucao"] = tabela["abaixo_resolucao"].astype(bool)
    tabela["sucesso"] = tabela["status"] == "resposta"
    return tabela