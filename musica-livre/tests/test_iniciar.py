"""O que dá para conferir dos atalhos sem instalar nada. A instalação de verdade roda no GitHub Actions."""

import importlib.util
import tomllib
from pathlib import Path

import pytest

from musica_livre.web import PORTA_PADRAO, Servidor

PROJETO = Path(__file__).parent.parent


@pytest.fixture
def iniciar(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("iniciar", PROJETO / "iniciar.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    monkeypatch.setattr(modulo, "CASA", tmp_path)
    return modulo


def test_bat_so_tem_ascii():
    """O cmd lê o arquivo na página de código do Windows: um acento viraria outra coisa."""
    assert (PROJETO / "iniciar.bat").read_bytes().isascii()


def test_mesma_porta_da_pagina(iniciar):
    assert iniciar.PORTA == PORTA_PADRAO


def test_dependencias_saem_do_pyproject(iniciar):
    projeto = tomllib.loads((PROJETO / "pyproject.toml").read_text(encoding="utf-8"))
    assert iniciar.ler_dependencias() == projeto["project"]["dependencies"]


def test_reconhece_a_propria_pagina(iniciar, monkeypatch):
    servidor = Servidor(None, 0)
    monkeypatch.setattr(iniciar, "PORTA", servidor.server_port)
    import threading

    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    try:
        assert iniciar.ja_aberto()
    finally:
        servidor.shutdown()
        servidor.server_close()
    assert not iniciar.ja_aberto()


def test_segunda_janela_espera_a_primeira(iniciar, monkeypatch):
    def desistir(segundos):
        raise TimeoutError("esperou")

    monkeypatch.setattr(iniciar.time, "sleep", desistir)
    with iniciar.uma_janela_por_vez():
        with pytest.raises(TimeoutError), iniciar.uma_janela_por_vez():
            pass
    with iniciar.uma_janela_por_vez():
        pass
