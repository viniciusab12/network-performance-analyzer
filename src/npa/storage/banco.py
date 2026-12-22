"""Gravação das medições em SQLite.

Todos os horários são gravados em UTC, como texto ISO 8601
(ex.: 2026-12-22T20:03:00.123456+00:00), porque o SQLite não tem
um tipo próprio para data e hora com fuso.
"""

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from npa.collectors.ping_parser import Tentativa
from npa.config import Configuracao, Destino

ESQUEMA = """
CREATE TABLE IF NOT EXISTS destinos (
    id        INTEGER PRIMARY KEY,
    nome      TEXT NOT NULL,
    endereco  TEXT NOT NULL UNIQUE,
    papel     TEXT NOT NULL CHECK (papel IN ('gateway', 'externo'))
);

CREATE TABLE IF NOT EXISTS sessoes (
    id           INTEGER PRIMARY KEY,
    inicio_utc   TEXT NOT NULL,
    fim_utc      TEXT,
    interface    TEXT NOT NULL,
    intervalo_s  REAL NOT NULL,
    timeout_ms   INTEGER NOT NULL,
    observacoes  TEXT
);

CREATE TABLE IF NOT EXISTS tentativas (
    id                INTEGER PRIMARY KEY,
    sessao_id         INTEGER NOT NULL REFERENCES sessoes (id),
    destino_id        INTEGER NOT NULL REFERENCES destinos (id),
    horario_utc       TEXT NOT NULL,
    seq               INTEGER NOT NULL,
    status            TEXT NOT NULL
                      CHECK (status IN ('resposta', 'tempo_esgotado', 'inacessivel', 'erro')),
    rtt_ms            REAL,
    ttl               INTEGER,
    abaixo_resolucao  INTEGER NOT NULL DEFAULT 0,
    UNIQUE (sessao_id, destino_id, seq)
);

CREATE INDEX IF NOT EXISTS idx_tentativas_destino_horario
    ON tentativas (destino_id, horario_utc);
"""


def conectar(caminho: str | Path) -> sqlite3.Connection:
    """Abre (ou cria) o banco e garante que as tabelas existem."""
    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    conexao = sqlite3.connect(caminho)
    # O SQLite só confere chaves estrangeiras com esta opção ligada.
    conexao.execute("PRAGMA foreign_keys = ON")
    # WAL: o dashboard pode ler enquanto o coletor grava.
    conexao.execute("PRAGMA journal_mode = WAL")
    conexao.executescript(ESQUEMA)
    return conexao


def para_texto_utc(horario: datetime) -> str:
    """Converte um horário com fuso em texto UTC. Recusa horário sem fuso."""
    if horario.tzinfo is None or horario.utcoffset() is None:
        raise ValueError(f"Horário sem fuso: {horario}. Use datetime.now(timezone.utc).")
    return horario.astimezone(timezone.utc).isoformat()


def registrar_destino(conexao: sqlite3.Connection, destino: Destino) -> int:
    """Grava o destino (ou atualiza nome e papel) e devolve o id dele."""
    with conexao:
        linha = conexao.execute(
            """
            INSERT INTO destinos (nome, endereco, papel) VALUES (?, ?, ?)
            ON CONFLICT (endereco) DO UPDATE SET nome = excluded.nome, papel = excluded.papel
            RETURNING id
            """,
            (destino.nome, destino.endereco, destino.papel),
        ).fetchone()
    return linha[0]


def iniciar_sessao(
    conexao: sqlite3.Connection,
    inicio: datetime,
    config: Configuracao,
    interface: str,
    observacoes: str = "",
) -> int:
    """Cria uma sessão de coleta e devolve o id dela."""
    with conexao:
        cursor = conexao.execute(
            """
            INSERT INTO sessoes (inicio_utc, interface, intervalo_s, timeout_ms, observacoes)
            VALUES (?, ?, ?, ?, ?)
            """,
            (para_texto_utc(inicio), interface, config.intervalo_s, config.timeout_ms, observacoes),
        )
    return cursor.lastrowid


def gravar_tentativa(
    conexao: sqlite3.Connection,
    sessao_id: int,
    destino_id: int,
    horario: datetime,
    seq: int,
    tentativa: Tentativa,
) -> None:
    """Grava uma tentativa de ping."""
    with conexao:
        conexao.execute(
            """
            INSERT INTO tentativas
                (sessao_id, destino_id, horario_utc, seq, status, rtt_ms, ttl, abaixo_resolucao)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                sessao_id,
                destino_id,
                para_texto_utc(horario),
                seq,
                tentativa.status.value,
                tentativa.rtt_ms,
                tentativa.ttl,
                int(tentativa.abaixo_resolucao),
            ),
        )


def encerrar_sessao(conexao: sqlite3.Connection, sessao_id: int, fim: datetime) -> None:
    """Registra o horário de fim da sessão."""
    with conexao:
        conexao.execute(
            "UPDATE sessoes SET fim_utc = ? WHERE id = ?",
            (para_texto_utc(fim), sessao_id),
        )