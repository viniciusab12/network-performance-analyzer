"""Testes da linha de comando que não dependem da rede."""

import pytest

from npa.cli import main


def test_interface_e_obrigatoria():
    with pytest.raises(SystemExit) as saida:
        main(["--duracao", "1"])
    assert saida.value.code == 2


def test_recusa_interface_desconhecida():
    with pytest.raises(SystemExit):
        main(["--interface", "Bluetooth"])


def test_recusa_duracao_zero():
    with pytest.raises(SystemExit):
        main(["--interface", "Wi-Fi", "--duracao", "0"])


def test_configuracao_inexistente_devolve_erro(capsys):
    codigo = main(["--interface", "Wi-Fi", "--config", "nao_existe.toml"])
    assert codigo == 2
    assert "não encontrado" in capsys.readouterr().err