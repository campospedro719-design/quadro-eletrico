import os

import pytest

from musica_livre import arquivos


@pytest.fixture
def travar(monkeypatch):
    """Faz as próximas trocas de arquivo falharem, como quando o antivírus está lendo o arquivo."""

    def travar(vezes):
        original, falhas = os.replace, iter(range(vezes))

        def replace(origem, destino):
            if next(falhas, None) is not None:
                raise PermissionError("em uso")
            original(origem, destino)

        monkeypatch.setattr(os, "replace", replace)

    monkeypatch.setattr(arquivos, "_ESPERA", 0)
    return travar


def test_espera_o_antivirus_soltar_o_arquivo(tmp_path, travar):
    origem, destino = tmp_path / "novo", tmp_path / "antigo"
    origem.write_text("novo")
    destino.write_text("antigo")
    travar(3)
    arquivos.substituir(origem, destino)
    assert destino.read_text() == "novo" and not origem.exists()


def test_desiste_quando_o_arquivo_nao_e_solto(tmp_path, travar):
    origem, destino = tmp_path / "novo", tmp_path / "antigo"
    origem.write_text("novo")
    destino.write_text("antigo")
    travar(1000)
    with pytest.raises(PermissionError):
        arquivos.substituir(origem, destino)
    assert destino.read_text() == "antigo" and origem.read_text() == "novo"
