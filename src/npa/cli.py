"""Linha de comando da coleta.

Uso: python -m npa.cli --interface Wi-Fi --duracao 30
"""

import argparse
import logging
import sys

from npa.collectors.coletor import coletar
from npa.config import ErroDeConfiguracao, carregar
from npa.storage.banco import conectar

RESUMO_POR_DESTINO = """
SELECT d.nome,
       COUNT(*)                                   AS tentativas,
       SUM(t.status = 'resposta')                 AS respostas,
       ROUND(AVG(t.rtt_ms), 1)                    AS rtt_medio_ms
FROM tentativas AS t
JOIN destinos AS d ON d.id = t.destino_id
WHERE t.sessao_id = ?
GROUP BY d.id
ORDER BY d.id
"""


def criar_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="npa", description="Coleta de ping para os destinos do config.toml.")
    parser.add_argument("--config", default="config.toml", help="arquivo de configuração (padrão: config.toml)")
    parser.add_argument("--duracao", type=float, default=30, help="duração da sessão em minutos (padrão: 30)")
    parser.add_argument("--interface", required=True, choices=["Wi-Fi", "Cabo"], help="tipo de conexão usada")
    parser.add_argument("--obs", default="", help="observações sobre o ambiente da coleta")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = criar_parser()
    args = parser.parse_args(argv)
    if args.duracao <= 0:
        parser.error("--duracao precisa ser maior que zero.")

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")

    try:
        config = carregar(args.config)
    except ErroDeConfiguracao as erro:
        print(f"Erro na configuração: {erro}", file=sys.stderr)
        return 2

    conexao = conectar(config.arquivo_banco)
    try:
        resumo = coletar(config, conexao, args.duracao * 60, args.interface, args.obs)
        print()
        print(f"Sessão {resumo.sessao_id} concluída.")
        print(f"  {'Horários previstos:':<22}{resumo.horarios_previstos}")
        print(f"  {'Horários pulados:':<22}{resumo.horarios_pulados}")
        print(f"  {'Tentativas gravadas:':<22}{resumo.tentativas_gravadas}")
        print(f"  {'Maior atraso:':<22}{resumo.maior_atraso_s * 1000:.0f} ms")
        print()
        print(f"  {'Destino':<16}{'Tentativas':>11}{'Respostas':>11}{'RTT médio':>11}")
        for nome, tentativas, respostas, rtt in conexao.execute(RESUMO_POR_DESTINO, (resumo.sessao_id,)):
            rtt_texto = f"{rtt} ms" if rtt is not None else "-"
            print(f"  {nome:<16}{tentativas:>11}{respostas:>11}{rtt_texto:>11}")
    except KeyboardInterrupt:
        print("\nColeta interrompida. As medições feitas até aqui foram gravadas.")
        return 130
    finally:
        conexao.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())