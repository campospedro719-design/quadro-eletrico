import csv
import json
import os
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path

import pytest

from musica_livre import registro as modulo
from musica_livre.registro import Entrada, Registro


def entrada(**trocas):
    dados = {
        "baixado_em": "2026-12-24T10:00:00-03:00",
        "id": "M4gD1WSo5mA",
        "titulo": "Canção livre; com ponto e vírgula",
        "canal": "Canal",
        "canal_url": "https://www.youtube.com/channel/UC1",
        "url": "https://www.youtube.com/watch?v=M4gD1WSo5mA",
        "licenca": "CC BY",
        "licenca_url": "https://creativecommons.org/licenses/by/4.0/",
        "motivo": "Marcado como Creative Commons",
        "alertas": ["um", "dois"],
        "conferido": True,
        "credito": "“Canção livre” — Canal",
        "arquivo": "Canção livre.mp3",
    }
    return Entrada(**{**dados, **trocas})


def ler_csv(caminho):
    with caminho.open(encoding="utf-8-sig", newline="") as origem:
        return list(csv.DictReader(origem, delimiter=";"))


def test_anota_e_lista_da_mais_nova_para_a_mais_antiga(tmp_path):
    registro = Registro(tmp_path / "ainda-nao-existe")
    assert registro.listar() == []
    assert registro.anotar(entrada(titulo="Primeira")) is True
    assert registro.anotar(entrada(titulo="Segunda")) is True
    assert [e.titulo for e in registro.listar()] == ["Segunda", "Primeira"]
    assert registro.listar()[1] == entrada(titulo="Primeira")


def test_csv_abre_certo_no_excel_em_portugues(tmp_path):
    registro = Registro(tmp_path)
    registro.anotar(entrada())
    assert registro.csv.read_bytes().startswith(b"\xef\xbb\xbf")
    (linha,) = ler_csv(registro.csv)
    assert {"Baixado em", "Link", "Licença", "Texto da licença", "Crédito para citar", "Arquivo"} < set(linha)
    assert linha["Título"] == "Canção livre; com ponto e vírgula"
    assert linha["Alertas"] == "um | dois"
    assert linha["Conferido por você"] == "sim"


@pytest.mark.parametrize("titulo", ["=HYPERLINK(1)", "+1", "-1", "@SUM(A1)"])
def test_titulo_de_terceiros_nao_vira_formula(tmp_path, titulo):
    registro = Registro(tmp_path)
    registro.anotar(entrada(titulo=titulo))
    assert ler_csv(registro.csv)[0]["Título"] == "'" + titulo


def test_csv_aberto_no_excel_nao_perde_o_registro(tmp_path, monkeypatch):
    registro = Registro(tmp_path)
    original = os.replace

    def travado(origem, destino):
        raise PermissionError("aberto em outro programa")

    monkeypatch.setattr(os, "replace", travado)
    monkeypatch.setattr("musica_livre.arquivos._ESPERA", 0)
    assert registro.anotar(entrada(titulo="Com o Excel aberto")) is False
    assert [e.titulo for e in registro.listar()] == ["Com o Excel aberto"]

    monkeypatch.setattr(os, "replace", original)
    assert registro.anotar(entrada(titulo="Depois de fechar")) is True
    assert [linha["Título"] for linha in ler_csv(registro.csv)] == ["Depois de fechar", "Com o Excel aberto"]
    assert not list(tmp_path.glob("*.tmp"))


def test_registro_de_versao_anterior_ou_posterior_continua_legivel(tmp_path):
    registro = Registro(tmp_path)
    antigo = {nome: valor for nome, valor in asdict(entrada()).items() if nome not in ("descricao", "publicado_em")}
    registro.jsonl.write_text(json.dumps({**antigo, "campo_novo": 1}) + "\n", encoding="utf-8")
    assert registro.listar() == [entrada()]


@pytest.mark.parametrize("linha", ["", "[]", "3", "null", '{"titulo": "sem o resto"}'])
def test_linha_que_nao_e_entrada_e_pulada(tmp_path, linha):
    registro = Registro(tmp_path)
    registro.jsonl.write_text(linha + "\n", encoding="utf-8")
    assert registro.listar() == []


def test_titulo_com_separador_de_linha_unicode_nao_se_perde(tmp_path):
    registro = Registro(tmp_path)
    registro.anotar(entrada(titulo="uma\u2028duas\x85três"))
    assert [e.titulo for e in registro.listar()] == ["uma\u2028duas\x85três"]


def test_linha_cortada_no_meio_de_um_acento_nao_impede_a_leitura(tmp_path):
    registro = Registro(tmp_path)
    registro.anotar(entrada(titulo="Boa"))
    inteira = registro.jsonl.read_bytes()
    for corte in range(len(inteira)):
        registro.jsonl.write_bytes(inteira + inteira[:corte])
        assert registro.listar()[-1].titulo == "Boa"


@pytest.mark.parametrize("codificacao", ["utf-8-sig", "cp1252"])
def test_arquivo_salvo_de_novo_por_um_editor_continua_no_historico(tmp_path, codificacao):
    registro = Registro(tmp_path)
    registro.anotar(entrada(credito="Canção livre"))
    registro.jsonl.write_text(registro.jsonl.read_text(encoding="utf-8"), encoding=codificacao)
    assert [e.id for e in registro.listar()] == ["M4gD1WSo5mA"]


def test_disco_cheio_na_copia_em_csv_nao_perde_o_registro(tmp_path, monkeypatch):
    registro = Registro(tmp_path)

    def cheio(*_, **__):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(modulo.csv, "writer", cheio)
    assert registro.anotar(entrada()) is False
    assert len(registro.listar()) == 1 and not list(tmp_path.glob("*.tmp"))


def test_pagina_e_linha_de_comando_gravam_ao_mesmo_tempo(tmp_path):
    codigo = (
        "import sys, pathlib; from musica_livre.registro import Entrada, Registro; r = Registro(pathlib.Path(sys.argv[1]))\n"
        "for n in range(40): r.anotar(Entrada(*[str(n)] * 9, [], False, '', ''))"
    )
    ambiente = {**os.environ, "PYTHONPATH": str(Path(modulo.__file__).parents[1])}
    processos = [subprocess.Popen([sys.executable, "-c", codigo, tmp_path], env=ambiente) for _ in range(2)]
    assert [p.wait() for p in processos] == [0, 0]
    assert not list(tmp_path.glob("*.tmp"))


def test_linha_danificada_nao_esconde_as_outras(tmp_path):
    registro = Registro(tmp_path)
    registro.anotar(entrada(titulo="Boa"))
    with registro.jsonl.open("a", encoding="utf-8") as saida:
        saida.write('{"titulo": "cortada pela falta de lu')
    registro.anotar(entrada(titulo="Outra boa"))
    assert [e.titulo for e in registro.listar()] == ["Outra boa", "Boa"]
