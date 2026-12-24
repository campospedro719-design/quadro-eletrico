import pytest

from musica_livre.alternativas import alternativas


def enderecos(**info):
    return {fonte.nome: fonte.url for grupo in alternativas(info) for fonte in grupo.fontes}


@pytest.mark.parametrize(
    ("titulo", "busca"),
    [
        ("Fulano - Festa (Official Video)", "Fulano+-+Festa"),
        ("Fulano - Festa [4K] (Letra)", "Fulano+-+Festa"),
        ("Fulano - Festa (Clipe Oficial)", "Fulano+-+Festa"),
        ("Fulano - Festa (Birthday Mix)", "Fulano+-+Festa+%28Birthday+Mix%29"),
        ("Canção & Pão = 100%", "Can%C3%A7%C3%A3o+%26+P%C3%A3o+%3D+100%25"),
        ("P!nk", "P%21nk"),
        ("Fulano - Festa | Ao vivo na praia | Canal Tal", "Fulano+-+Festa"),
        ("| Festa", "%7C+Festa"),
        ("(Official Video)", "%28Official+Video%29"),
    ],
)
def test_busca_pelo_titulo(titulo, busca):
    assert enderecos(title=titulo)["Bandcamp"].endswith("&q=" + busca)


def test_busca_pela_ficha_da_gravacao_quando_existe():
    url = enderecos(title="Festa", track="Festa", artists=["Fulano", "Beltrano"])["Bandcamp"]
    assert url.endswith("&q=Fulano+Festa")


def test_sinais_e_operadores_do_internet_archive_sao_neutralizados():
    url = enderecos(title='A-ha: "This" OR (that) NOT* mine')["Internet Archive"]
    assert url.endswith("&query=a+ha+++this++or++that++not++mine")


def test_busca_no_youtube_ja_vem_filtrada_por_creative_commons():
    assert "sp=EgIwAQ%253D%253D" in enderecos(title="Festa")["YouTube só com Creative Commons"]
