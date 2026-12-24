import pytest

from musica_livre.autorizacoes import Autorizacao
from musica_livre.licenca import BLOQUEADO, CONFERIR, LIBERADO, avaliar, licenca_cc, licencas_citadas

CC_NO_YOUTUBE = "Creative Commons Attribution license (reuse allowed)"


def video(**dados):
    return {"id": "M4gD1WSo5mA", "title": "Música", "channel": "Canal", "description": "", "live_status": "not_live", **dados}


def test_creative_commons_sem_contradicao_libera():
    decisao = avaliar(video(license=CC_NO_YOUTUBE))
    assert decisao.situacao == LIBERADO
    assert decisao.licenca.nome.startswith("CC BY ")
    assert decisao.alertas == ()


@pytest.mark.parametrize("licenca", [None, "", "Standard YouTube License", "Licença padrão", "commons", "creative"])
def test_sem_marcacao_creative_commons_bloqueia(licenca):
    decisao = avaliar(video(license=licenca))
    assert decisao.situacao == BLOQUEADO
    assert decisao.licenca is None


def test_dados_vazios_bloqueiam():
    assert avaliar({}).situacao == BLOQUEADO


@pytest.mark.parametrize(
    "titulo",
    ["Música livre [Creative Commons]", "No Copyright Music", "FREE MUSIC sem direitos autorais", "Royalty Free"],
)
def test_titulo_que_se_diz_livre_nao_e_licenca(titulo):
    decisao = avaliar(video(title=titulo, description="Música sem copyright, pode usar à vontade! Creative Commons"))
    assert decisao.situacao == BLOQUEADO


@pytest.mark.parametrize("estado", ["is_live", "is_upcoming", "post_live"])
def test_transmissao_ao_vivo_bloqueia_mesmo_com_licenca(estado):
    assert avaliar(video(license=CC_NO_YOUTUBE, live_status=estado)).situacao == BLOQUEADO


def test_live_ja_encerrada_segue_a_regra_normal():
    assert avaliar(video(license=CC_NO_YOUTUBE, live_status="was_live")).situacao == LIBERADO


@pytest.mark.parametrize(
    ("dados", "trecho"),
    [
        ({"track": "Faixa", "artist": "Artista"}, "“Faixa”, de Artista"),
        ({"track": "Faixa", "artists": ["Um", "Dois"]}, "Um, Dois"),
        ({"album": "Disco"}, "“Disco”, de artista não informado"),
        ({"description": "Provided to YouTube by Distribuidora"}, "distribuidora"),
        ({"description": "© 2026 All Rights Reserved."}, "todos os direitos reservados"),
        ({"description": "TODOS OS DIREITOS RESERVADOS"}, "todos os direitos reservados"),
        ({"description": "No copyright infringement intended"}, "não ser dono"),
        ({"description": "I don't own the rights to this song"}, "não ser dono"),
        ({"description": "Não possuo os direitos desta música"}, "não ser dono"),
        ({"description": "This is fair use"}, "fair use"),
        ({"title": "Canção famosa (Cover)"}, "cover"),
        ({"title": "Canção famosa - Fulano Remix"}, "remix"),
        ({"title": "Canção famosa KARAOKÊ"}, "karaokê"),
    ],
)
def test_creative_commons_com_contradicao_pede_conferencia(dados, trecho):
    decisao = avaliar(video(license=CC_NO_YOUTUBE, **dados))
    assert decisao.situacao == CONFERIR
    assert any(trecho in alerta for alerta in decisao.alertas), decisao.alertas


@pytest.mark.parametrize("titulo", ["Discover the sea", "Recovery", "Coverage"])
def test_palavra_parecida_com_cover_nao_gera_alerta(titulo):
    assert avaliar(video(license=CC_NO_YOUTUBE, title=titulo)).situacao == LIBERADO


def test_licenca_so_na_descricao_pede_conferencia_e_nunca_libera_sozinha():
    decisao = avaliar(video(description="Music: https://creativecommons.org/licenses/by-nc/4.0/"))
    assert decisao.situacao == CONFERIR
    assert decisao.licenca.nome == "CC BY-NC 4.0"


def test_descricao_mais_restritiva_que_a_marcacao_vence():
    decisao = avaliar(video(license=CC_NO_YOUTUBE, description="CC BY-NC-ND 4.0"))
    assert decisao.situacao == CONFERIR
    assert decisao.licenca.nome == "CC BY-NC-ND 4.0"


def test_descricao_que_confirma_a_marcacao_nao_gera_alerta():
    assert avaliar(video(license=CC_NO_YOUTUBE, description="CC BY 4.0 creativecommons.org/licenses/by/4.0")).situacao == LIBERADO


def test_varias_licencas_citadas_sao_listadas():
    decisao = avaliar(video(description="Trilha 1: CC BY 4.0. Trilha 2: CC BY-SA 3.0."))
    assert decisao.situacao == CONFERIR
    assert "CC BY 4.0, CC BY-SA 3.0" in decisao.alertas[0]


def test_autorizacao_registrada_libera_e_mostra_o_comprovante():
    autorizacao = Autorizacao("canal", "UC1", "Meu canal", "proprio", "Gravação minha de 2024", "2026-12-24T10:00:00-03:00")
    decisao = avaliar(video(), autorizacao)
    assert decisao.situacao == LIBERADO
    assert "Meu canal" in decisao.motivo and "Gravação minha de 2024" in decisao.motivo
    assert decisao.licenca.nome == "Conteúdo próprio"


@pytest.mark.parametrize(
    ("texto", "nomes"),
    [
        ("Licensed under CC BY 4.0", ["CC BY 4.0"]),
        ("released under CC-BY 4.0.", ["CC BY 4.0"]),
        ("cc by-sa 3.0", ["CC BY-SA 3.0"]),
        ("CC-BY-NC-ND 4.0", ["CC BY-NC-ND 4.0"]),
        ("CC BY NC SA 4.0", ["CC BY-NC-SA 4.0"]),
        ("http://creativecommons.org/licenses/by/3.0/", ["CC BY 3.0"]),
        ("CC BY 3.0 https://creativecommons.org/licenses/by/3.0/deed.pt_BR", ["CC BY 3.0"]),
        ("https://creativecommons.org/publicdomain/zero/1.0/", ["CC0 1.0"]),
        ("https://creativecommons.org/publicdomain/mark/1.0/", ["Domínio público"]),
        ("CC0", ["CC0 1.0"]),
        ("Creative Commons", []),
        ("CC BY", []),
        ("ACC BY 4.0", []),
        ("CC BY-NC-XX 4.0", []),
        ("https://creativecommons.org/licenses/", []),
        ("https://creativecommons.org/licenses/sampling/1.0/", []),
        ("", []),
    ],
)
def test_licencas_citadas_em_texto(texto, nomes):
    assert [licenca.nome for licenca in licencas_citadas(texto)] == nomes


@pytest.mark.parametrize(
    ("codigo", "trecho"),
    [
        ("by", "usar e editar, inclusive comercialmente, citando o crédito."),
        ("by-sa", "mesma licença"),
        ("by-nd", "sem alterar, inclusive comercialmente"),
        ("by-nc", "não comercialmente"),
        ("by-nc-nd", "sem alterar, mas não comercialmente"),
        ("zero", "Uso livre"),
    ],
)
def test_resumo_do_que_a_licenca_permite(codigo, trecho):
    assert trecho in licenca_cc(codigo, "4.0").uso
