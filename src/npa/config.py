"""Lê e valida a configuração do projeto (config.toml).

Os endereços dos destinos são passados ao comando ping, então só são
aceitos endereços IP válidos. Nomes como "google.com" ficam de fora:
a resolução de DNS somaria o tempo e as falhas do DNS à medição.
"""

import ipaddress
import tomllib
from dataclasses import dataclass, field, fields
from pathlib import Path

PAPEIS_VALIDOS = ("gateway", "externo")


class ErroDeConfiguracao(ValueError):
    """A configuração está ausente ou tem algum valor inválido."""


@dataclass(frozen=True)
class Destino:
    nome: str
    endereco: str
    papel: str
    # RTT típico do destino nesta rede, vindo da calibração. Sem ele, os alertas
    # usam a mediana do próprio destino na sessão analisada.
    referencia_ms: float | None = None


@dataclass(frozen=True)
class ConfigAlertas:
    """Margens dos alertas (seção [alertas] do config.toml). Ver docs/calibracao.md."""

    margem_atencao_ms: float = 2.0
    margem_degradado_ms: float = 10.0
    perda_atencao_pct: float = 2.0
    perda_degradado_pct: float = 5.0
    variacao_atencao_ms: float = 15.0
    variacao_degradado_ms: float = 30.0


@dataclass(frozen=True)
class Configuracao:
    intervalo_s: float
    timeout_ms: int
    arquivo_banco: Path
    destinos: tuple[Destino, ...]
    alertas: ConfigAlertas = field(default_factory=ConfigAlertas)

    def referencias(self) -> dict[str, float]:
        """Referências de RTT informadas na configuração, por nome de destino."""
        return {d.nome: d.referencia_ms for d in self.destinos if d.referencia_ms is not None}


def carregar(caminho: str | Path) -> Configuracao:
    """Lê um arquivo TOML e devolve a configuração já validada."""
    caminho = Path(caminho)
    try:
        texto = caminho.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise ErroDeConfiguracao(f"Arquivo de configuração não encontrado: {caminho}") from None
    try:
        dados = tomllib.loads(texto)
    except tomllib.TOMLDecodeError as erro:
        raise ErroDeConfiguracao(f"TOML inválido em {caminho}: {erro}") from None
    return validar(dados)


def validar(dados: dict) -> Configuracao:
    """Confere cada valor e monta a Configuracao."""
    coleta = dados.get("coleta", {})
    intervalo_s = float(coleta.get("intervalo_s", 1.0))
    timeout_ms = int(coleta.get("timeout_ms", 1000))

    if intervalo_s <= 0:
        raise ErroDeConfiguracao("intervalo_s precisa ser maior que zero.")
    # Se o prazo de resposta passar do intervalo, uma tentativa invade a seguinte.
    if not 0 < timeout_ms <= intervalo_s * 1000:
        raise ErroDeConfiguracao("timeout_ms precisa estar entre 1 e o intervalo, em ms.")

    destinos = tuple(_validar_destino(item) for item in dados.get("destinos", []))

    nomes = [d.nome for d in destinos]
    if len(nomes) != len(set(nomes)):
        raise ErroDeConfiguracao("Há destinos com o mesmo nome.")
    papeis = [d.papel for d in destinos]
    if papeis.count("gateway") != 1:
        raise ErroDeConfiguracao("É preciso exatamente um destino com papel 'gateway'.")
    if papeis.count("externo") < 1:
        raise ErroDeConfiguracao("É preciso pelo menos um destino com papel 'externo'.")

    arquivo_banco = Path(dados.get("banco", {}).get("arquivo", "data/npa.db"))
    alertas = _validar_alertas(dados.get("alertas", {}))
    return Configuracao(intervalo_s, timeout_ms, arquivo_banco, destinos, alertas)


def _validar_alertas(secao: dict) -> ConfigAlertas:
    validas = {f.name for f in fields(ConfigAlertas)}
    desconhecidas = set(secao) - validas
    if desconhecidas:
        # Pega erros de digitação, que senão seriam ignorados em silêncio.
        raise ErroDeConfiguracao(f"Chave desconhecida em [alertas]: {', '.join(sorted(desconhecidas))}")
    valores = {}
    for chave, valor in secao.items():
        if not isinstance(valor, (int, float)) or valor <= 0:
            raise ErroDeConfiguracao(f"[alertas] {chave} precisa ser um número maior que zero.")
        valores[chave] = float(valor)
    alertas = ConfigAlertas(**valores)
    pares = [
        ("margem_atencao_ms", "margem_degradado_ms"),
        ("perda_atencao_pct", "perda_degradado_pct"),
        ("variacao_atencao_ms", "variacao_degradado_ms"),
    ]
    for atencao, degradado in pares:
        if getattr(alertas, atencao) >= getattr(alertas, degradado):
            raise ErroDeConfiguracao(f"[alertas] {atencao} precisa ser menor que {degradado}.")
    return alertas


def _validar_destino(item: dict) -> Destino:
    try:
        nome, endereco, papel = item["nome"], item["endereco"], item["papel"]
    except KeyError as campo:
        raise ErroDeConfiguracao(f"Destino sem o campo {campo}: {item}") from None
    try:
        ip = ipaddress.ip_address(endereco)
    except ValueError:
        raise ErroDeConfiguracao(f"Endereço IP inválido no destino {nome!r}: {endereco!r}") from None
    if papel not in PAPEIS_VALIDOS:
        raise ErroDeConfiguracao(f"Papel {papel!r} inválido no destino {nome!r}.")
    referencia = item.get("referencia_ms")
    if referencia is not None and (not isinstance(referencia, (int, float)) or referencia <= 0):
        raise ErroDeConfiguracao(f"referencia_ms do destino {nome!r} precisa ser um número maior que zero.")
    return Destino(nome, str(ip), papel, None if referencia is None else float(referencia))
