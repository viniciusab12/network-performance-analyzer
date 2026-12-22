"""Testes da Etapa 0: confirmam que o ambiente foi montado corretamente."""

import sys
import tomllib
from pathlib import Path

import npa

RAIZ = Path(__file__).resolve().parents[1]


def test_versao_do_python():
    assert sys.version_info >= (3, 12)


def test_pacote_instalado_na_versao_do_projeto():
    projeto = tomllib.loads((RAIZ / "pyproject.toml").read_text(encoding="utf-8"))
    assert npa.__version__ == projeto["project"]["version"]


def test_configuracao_de_exemplo_e_um_toml_valido():
    config = tomllib.loads((RAIZ / "config.example.toml").read_text(encoding="utf-8"))
    papeis = [destino["papel"] for destino in config["destinos"]]
    assert papeis.count("gateway") == 1
    assert papeis.count("externo") >= 2