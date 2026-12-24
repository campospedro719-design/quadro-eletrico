import json

import pytest

from musica_livre.autorizacoes import CANAL, VIDEO, ArquivoIlegivel, AutorizacaoInvalida, Autorizacoes

COMPROVANTE = "E-mail do titular em 10/12/2026"


@pytest.fixture
def autorizacoes(tmp_path):
    return Autorizacoes(tmp_path / "autorizacoes.json")


def test_sem_arquivo_nao_ha_autorizacao(autorizacoes):
    assert autorizacoes.listar() == []
    assert autorizacoes.para("v1", "c1") is None


def test_canal_autorizado_vale_para_qualquer_video_dele(autorizacoes):
    autorizacoes.registrar(CANAL, "UC1", "Meu canal", "proprio", COMPROVANTE)
    assert autorizacoes.para("qualquer", "UC1").nome == "Meu canal"
    assert autorizacoes.para("qualquer", "UC2") is None


def test_video_autorizado_nao_libera_o_canal(autorizacoes):
    autorizacoes.registrar(VIDEO, "v1", "Música", "dominio-publico", COMPROVANTE)
    assert autorizacoes.para("v1", "UC1") is not None
    assert autorizacoes.para("v2", "UC1") is None


def test_id_de_canal_nao_se_confunde_com_id_de_video(autorizacoes):
    autorizacoes.registrar(VIDEO, "mesmo-id", "Música", "proprio", COMPROVANTE)
    assert autorizacoes.para("outro", "mesmo-id") is None


def test_canal_sem_id_nunca_casa_com_nada(autorizacoes):
    with pytest.raises(AutorizacaoInvalida, match="código do canal"):
        autorizacoes.registrar(CANAL, "", "Canal", "proprio", COMPROVANTE)
    assert autorizacoes.para(None, None) is None


@pytest.mark.parametrize("comprovante", ["", "   ", "ok", "é  meu"])
def test_comprovante_vazio_ou_curto_e_recusado(autorizacoes, comprovante):
    with pytest.raises(AutorizacaoInvalida, match="comprovante"):
        autorizacoes.registrar(VIDEO, "v1", "Música", "proprio", comprovante)
    assert autorizacoes.listar() == []


def test_registrar_de_novo_substitui(autorizacoes):
    autorizacoes.registrar(VIDEO, "v1", "Música", "proprio", COMPROVANTE)
    autorizacoes.registrar(VIDEO, "v1", "Música", "autorizacao", "Contrato 42, cláusula 3")
    assert [a.fundamento for a in autorizacoes.listar()] == ["autorizacao"]


def test_remover(autorizacoes):
    autorizacoes.registrar(VIDEO, "v1", "Música", "proprio", COMPROVANTE)
    assert autorizacoes.remover(VIDEO, "v1") is True
    assert autorizacoes.remover(VIDEO, "v1") is False
    assert autorizacoes.para("v1", None) is None


@pytest.mark.parametrize(
    "conteudo",
    ["{ quebrado", '{"tipo": "video"}', '[{"tipo": "video"}]', json.dumps([{"tipo": "tudo", "id": "x", "nome": "", "fundamento": "proprio", "comprovante": "", "registrada_em": ""}])],
)
def test_arquivo_danificado_nao_e_tratado_como_vazio_nem_sobrescrito(autorizacoes, conteudo):
    autorizacoes.arquivo.write_text(conteudo, encoding="utf-8")
    with pytest.raises(ArquivoIlegivel):
        autorizacoes.para("v1", "UC1")
    with pytest.raises(ArquivoIlegivel):
        autorizacoes.registrar(VIDEO, "v1", "Música", "proprio", COMPROVANTE)
    assert autorizacoes.arquivo.read_text(encoding="utf-8") == conteudo
