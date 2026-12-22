"""Relatório de uma sessão de coleta no terminal.

Uso: python -m npa.relatorio --sessao 2
"""

import argparse
import math
import sqlite3
import sys
from zoneinfo import ZoneInfo

import pandas as pd

from npa.analysis.dados import carregar_tentativas
from npa.analysis.resumo import horarios_sem_medicao, resumo_por_destino
from npa.config import ErroDeConfiguracao, carregar

# (rótulo, coluna do resumo, casas decimais)
LINHAS = [
    ("RTT (ms)", None, None),
    ("  Respostas", "respostas", 0),
    ("  Mínimo", "min_ms", 1),
    ("  Mediana", "mediana_ms", 1),
    ("  P95", "p95_ms", 1),
    ("  P99", "p99_ms", 1),
    ("  Máximo", "max_ms", 1),
    ("  Média", "media_ms", 1),
    ("  Desvio padrão", "desvio_ms", 1),
    ("  Variação de RTT", "variacao_media_ms", 2),
    ("Perda", None, None),
    ("  Enviadas", "enviadas", 0),
    ("  Perdidas", "perdidas", 0),
    ("  Erros locais", "erros", 0),
    ("  Perda (%)", "perda_pct", 2),
    ("  Perda máx. 95% (%)", "perda_max_95_pct", 2),
    ("Disponibilidade", None, None),
    ("  Interrupções", "interrupcoes", 0),
    ("  Indisponível (s)", "indisponivel_s", 0),
    ("  Disponibilidade (%)", "disponibilidade_pct", 2),
]


def formatar(valor, casas: int) -> str:
    """Número com vírgula decimal; '-' quando não há valor (ex.: P99 sem amostra)."""
    if valor is None or (isinstance(valor, float) and math.isnan(valor)):
        return "-"
    return f"{valor:.{casas}f}".replace(".", ",")


def montar_relatorio(conexao: sqlite3.Connection, sessao_id: int, fuso: str = "America/Sao_Paulo") -> str:
    sessao = conexao.execute(
        "SELECT inicio_utc, fim_utc, interface, intervalo_s, observacoes FROM sessoes WHERE id = ?",
        (sessao_id,),
    ).fetchone()
    if sessao is None:
        raise LookupError(f"Sessão {sessao_id} não encontrada.")
    inicio_utc, fim_utc, interface, intervalo_s, observacoes = sessao

    local = ZoneInfo(fuso)

    def hora_local(texto):
        if texto is None:
            return "não encerrada"
        return pd.Timestamp(texto).tz_convert(local).strftime("%d/%m/%Y %H:%M:%S")

    tentativas = carregar_tentativas(conexao, sessao_id)
    resumo = resumo_por_destino(tentativas, intervalo_s)

    saida = [
        f"Sessão {sessao_id} ({interface})",
        f"  Início: {hora_local(inicio_utc)}   Fim: {hora_local(fim_utc)}   ({fuso})",
        f"  Observações: {observacoes or '-'}",
        f"  Horários medidos: {tentativas['seq'].nunique()}   "
        f"Horários sem medição (lacunas): {horarios_sem_medicao(tentativas)}",
        "",
    ]
    largura = max(16, *(len(d) + 2 for d in resumo.index))
    saida.append(f"{'':<24}" + "".join(f"{d:>{largura}}" for d in resumo.index))
    for rotulo, coluna, casas in LINHAS:
        if coluna is None:
            saida.append(rotulo)
            continue
        valores = "".join(f"{formatar(resumo.loc[d, coluna], casas):>{largura}}" for d in resumo.index)
        saida.append(f"{rotulo:<24}{valores}")
    return "\n".join(saida)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="npa.relatorio", description="Relatório de uma sessão de coleta.")
    parser.add_argument("--sessao", type=int, required=True, help="id da sessão")
    parser.add_argument("--config", default="config.toml", help="arquivo de configuração (padrão: config.toml)")
    args = parser.parse_args(argv)

    try:
        config = carregar(args.config)
    except ErroDeConfiguracao as erro:
        print(f"Erro na configuração: {erro}", file=sys.stderr)
        return 2
    if not config.arquivo_banco.exists():
        print(f"Banco não encontrado: {config.arquivo_banco}", file=sys.stderr)
        return 2

    conexao = sqlite3.connect(config.arquivo_banco)
    try:
        print(montar_relatorio(conexao, args.sessao))
    except LookupError as erro:
        print(erro, file=sys.stderr)
        return 2
    finally:
        conexao.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())