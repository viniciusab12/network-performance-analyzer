"""Lê e valida a configuração do projeto (config.toml).

Os endereços dos destinos são passados ao comando ping, então só são
aceitos endereços IP válidos. Nomes como "google.com" ficam de fora:
a resolução de DNS somaria o tempo e as falhas do DNS à medição.
"""

import ipaddress
import tomllib
from dataclasses import dataclass
from pathlib import Path

PAPEIS_VALIDOS = ("gateway", "externo")


class ErroDeConfiguracao(ValueError):
    """A configuração está ausente ou tem algum valor inválido."""


@dataclass(frozen=True)
class Destino:
    nome: str
    endereco: str
    papel: str


@dataclass(frozen=True)
class Configuracao:
    intervalo_s: float
    timeout_ms: int
    arquivo_banco: Path
    destinos: tuple[Destino, ...]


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
    return Configuracao(intervalo_s, timeout_ms, arquivo_banco, destinos)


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
    return Destino(nome, str(ip), papel)