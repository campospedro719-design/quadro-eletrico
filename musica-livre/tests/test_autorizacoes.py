import json
from datetime import datetime

import pytest

from musica_livre.autorizacoes import CANAL, VIDEO, ArquivoIlegivel, AutorizacaoInvalida, Autorizacoes

COMPROVANTE = "E-mail do titular em 10/12/2026"
LIMITE = datetime.now().year - 71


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
    autorizacoes.registrar(VIDEO, "v1", "Música", "autorizacao", COMPROVANTE)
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


def test_licenca_fora_do_youtube_exige_o_link(autorizacoes):
    with pytest.raises(AutorizacaoInvalida, match="link"):
        autorizacoes.registrar(VIDEO, "v1", "Música", "licenca-livre", "O autor disse que pode usar")
    autorizacoes.registrar(VIDEO, "v1", "Música", "licenca-livre", "CC BY 4.0 em https://exemplo.net/licenca")
    assert autorizacoes.para("v1", None) is not None


def test_dominio_publico_guarda_os_anos_no_comprovante(autorizacoes):
    nova = autorizacoes.registrar(VIDEO, "v1", "Valsa", "dominio-publico", COMPROVANTE, LIMITE, LIMITE)
    assert nova.comprovante == f"último autor morto, ou obra anônima publicada, em {LIMITE}; gravação de {LIMITE}. {COMPROVANTE}"


@pytest.mark.parametrize(
    ("morte", "gravacao", "motivo"),
    [
        (None, LIMITE, "Se o autor é desconhecido"),
        (LIMITE, None, "Informe o ano"),
        (LIMITE + 1, LIMITE, "composição ainda é protegida"),
        (1827, LIMITE + 1, "gravação ainda é protegida"),
        (1900, 85, "quatro algarismos"),
        (-5, 1900, "quatro algarismos"),
    ],
)
def test_dominio_publico_exige_composicao_e_gravacao_fora_do_prazo(autorizacoes, morte, gravacao, motivo):
    with pytest.raises(AutorizacaoInvalida, match=motivo):
        autorizacoes.registrar(VIDEO, "v1", "Sinfonia", "dominio-publico", COMPROVANTE, morte, gravacao)
    assert autorizacoes.listar() == []


def test_dominio_publico_nao_vale_para_canal_inteiro(autorizacoes):
    with pytest.raises(AutorizacaoInvalida, match="música por música"):
        autorizacoes.registrar(CANAL, "UC1", "Canal", "dominio-publico", COMPROVANTE, LIMITE, LIMITE)


@pytest.mark.parametrize(("tipo", "fundamento"), [("tudo", "proprio"), (VIDEO, "porque-sim")])
def test_tipo_ou_fundamento_desconhecido_nao_estraga_o_arquivo(autorizacoes, tipo, fundamento):
    with pytest.raises(AutorizacaoInvalida):
        autorizacoes.registrar(tipo, "v1", "Música", fundamento, COMPROVANTE)
    assert autorizacoes.listar() == []


def test_registrar_de_novo_substitui(autorizacoes):
    autorizacoes.registrar(VIDEO, "v1", "Música", "proprio", COMPROVANTE)
    autorizacoes.registrar(VIDEO, "v1", "Música", "autorizacao", "Contrato 42, cláusula 3")
    assert [a.fundamento for a in autorizacoes.listar()] == ["autorizacao"]


def test_mexer_em_uma_nao_afeta_as_outras(autorizacoes):
    for codigo in ("v1", "v2", "v3"):
        autorizacoes.registrar(VIDEO, codigo, f"Música {codigo}", "proprio", COMPROVANTE)
    autorizacoes.registrar(VIDEO, "v2", "Música v2", "autorizacao", "Contrato 42, cláusula 3")
    autorizacoes.remover(VIDEO, "v1")
    assert [(a.id, a.fundamento) for a in autorizacoes.listar()] == [("v3", "proprio"), ("v2", "autorizacao")]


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
