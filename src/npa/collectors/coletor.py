"""Laço de coleta: envia um ping por destino a cada intervalo e grava o resultado.

Agendamento: a tentativa n é marcada para inicio + (n - 1) * intervalo, medido
num relógio monotônico. Esperar sempre "1 segundo depois da anterior" acumularia
o atraso de cada volta; marcar horários fixos impede esse acúmulo.

Lacunas: se o coletor se atrasar um intervalo inteiro ou mais (notebook suspenso,
PC travado), os horários perdidos são pulados. Como seq é o número do horário,
um seq sem nenhuma linha no banco indica lacuna de coleta, e não perda na rede.
"""

import logging
import time
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass
from datetime import datetime, timezone

from npa.collectors.ping_collector import executar_ping
from npa.config import Configuracao
from npa.storage.banco import encerrar_sessao, gravar_tentativa, iniciar_sessao, registrar_destino

log = logging.getLogger(__name__)


def agora_utc() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class Resumo:
    sessao_id: int
    horarios_previstos: int = 0
    horarios_pulados: int = 0
    tentativas_gravadas: int = 0
    maior_atraso_s: float = 0.0


def coletar(
    config: Configuracao,
    conexao,
    duracao_s: float,
    interface: str,
    observacoes: str = "",
    *,
    pingar=executar_ping,
    relogio=time.monotonic,
    dormir=time.sleep,
    agora=agora_utc,
) -> Resumo:
    """Executa uma sessão de coleta e devolve o resumo dela."""
    ids = {d.endereco: registrar_destino(conexao, d) for d in config.destinos}
    sessao_id = iniciar_sessao(conexao, agora(), config, interface, observacoes)
    resumo = Resumo(sessao_id, horarios_previstos=int(duracao_s // config.intervalo_s))
    log.info("Sessão %d iniciada: %d horários, %d destinos.", sessao_id, resumo.horarios_previstos, len(ids))

    pendentes = []  # (futuro, destino_id, horario, seq)

    def gravar_concluidas(esperar: bool) -> None:
        if esperar:
            wait([p[0] for p in pendentes])
        for item in [p for p in pendentes if p[0].done()]:
            futuro, destino_id, horario, seq = item
            gravar_tentativa(conexao, sessao_id, destino_id, horario, seq, futuro.result())
            resumo.tentativas_gravadas += 1
            pendentes.remove(item)

    inicio = relogio()
    # O dobro de threads permite que um horário comece antes de o anterior terminar.
    with ThreadPoolExecutor(max_workers=2 * len(ids)) as pool:
        try:
            for seq in range(1, resumo.horarios_previstos + 1):
                alvo = inicio + (seq - 1) * config.intervalo_s
                atraso = relogio() - alvo
                if atraso >= config.intervalo_s:
                    resumo.horarios_pulados += 1
                    continue
                if atraso < 0:
                    dormir(-atraso)
                resumo.maior_atraso_s = max(resumo.maior_atraso_s, relogio() - alvo)

                horario = agora()
                for endereco, destino_id in ids.items():
                    futuro = pool.submit(pingar, endereco, config.timeout_ms)
                    pendentes.append((futuro, destino_id, horario, seq))
                gravar_concluidas(esperar=False)

                if seq % 60 == 0:
                    log.info("%d de %d horários concluídos.", seq, resumo.horarios_previstos)
        finally:
            # Também roda no Ctrl+C: grava o que já voltou e fecha a sessão.
            gravar_concluidas(esperar=True)
            encerrar_sessao(conexao, sessao_id, agora())

    if resumo.horarios_pulados:
        log.warning("%d horários pulados (lacunas de coleta).", resumo.horarios_pulados)
    return resumo