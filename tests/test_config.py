"""Testes da leitura e validação da configuração."""

from pathlib import Path

import pytest

from npa.config import ErroDeConfiguracao, carregar, validar

RAIZ = Path(__file__).resolve().parents[1]


def config_valida():
    """Configuração mínima válida, usada como base nos testes."""
    return {
        "coleta": {"intervalo_s": 1.0, "timeout_ms": 1000},
        "banco": {"arquivo": "data/npa.db"},
        "destinos": [
            {"nome": "Gateway", "endereco": "192.168.2.1", "papel": "gateway"},
            {"nome": "Google DNS", "endereco": "8.8.8.8", "papel": "externo"},
        ],
    }


def test_carrega_o_arquivo_de_exemplo():
    config = carregar(RAIZ / "config.example.toml")
    assert config.intervalo_s == 1.0
    assert config.timeout_ms == 1000
    assert [d.papel for d in config.destinos] == ["gateway", "externo", "externo"]


def test_arquivo_inexistente_gera_erro_claro():
    with pytest.raises(ErroDeConfiguracao, match="não encontrado"):
        carregar(RAIZ / "nao_existe.toml")


@pytest.mark.parametrize(
    "endereco",
    ["8.8.8.8 & calc", "google.com", "999.1.1.1", ""],
)
def test_rejeita_endereco_que_nao_e_ip(endereco):
    dados = config_valida()
    dados["destinos"][1]["endereco"] = endereco
    with pytest.raises(ErroDeConfiguracao, match="IP inválido"):
        validar(dados)


def test_exige_exatamente_um_gateway():
    dados = config_valida()
    dados["destinos"][1]["papel"] = "gateway"
    with pytest.raises(ErroDeConfiguracao, match="gateway"):
        validar(dados)


def test_rejeita_papel_desconhecido():
    dados = config_valida()
    dados["destinos"][1]["papel"] = "servidor"
    with pytest.raises(ErroDeConfiguracao, match="Papel"):
        validar(dados)


def test_timeout_nao_pode_passar_do_intervalo():
    dados = config_valida()
    dados["coleta"]["timeout_ms"] = 1500
    with pytest.raises(ErroDeConfiguracao, match="timeout_ms"):
        validar(dados)