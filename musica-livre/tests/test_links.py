import pytest

from musica_livre.links import PLAYLIST, VIDEO, LinkInvalido, interpretar, interpretar_varios, url_da_playlist, url_do_video

ID = "M4gD1WSo5mA"
LISTA = "PLtqgLxi_YQ7gSB5tQ1vXsoTvDpmBMMtSZ"


@pytest.mark.parametrize(
    "texto",
    [
        f"https://www.youtube.com/watch?v={ID}",
        f"http://youtube.com/watch?v={ID}",
        f"youtube.com/watch?v={ID}",
        f"  https://m.youtube.com/watch?v={ID}&t=42s  ",
        f"https://music.youtube.com/watch?v={ID}&si=abc",
        f"https://youtu.be/{ID}?si=rastreio",
        f"https://www.youtube.com/shorts/{ID}?feature=share",
        f"https://www.youtube.com/live/{ID}",
        f"https://www.youtube.com/embed/{ID}",
        f"https://www.youtube-nocookie.com/embed/{ID}",
        f"<https://youtu.be/{ID}>",
        f"(https://youtu.be/{ID}).",
        f"“https://youtu.be/{ID}”,",
        f"https://youtu.be/{ID}!",
        f"https://youtu.be/{ID}…",
        f"*https://youtu.be/{ID}*",
        f"\u200bhttps://youtu.be/{ID}\u200e",
        f"HTTPS://WWW.YOUTUBE.COM/watch?v={ID}",
        f"https://www.youtube.com/watch?app=desktop&v={ID}#t=1",
    ],
)
def test_formas_de_link_de_video(texto):
    link = interpretar(texto)
    assert (link.tipo, link.id) == (VIDEO, ID)
    assert url_do_video(link.id) == f"https://www.youtube.com/watch?v={ID}"


def test_video_dentro_de_playlist_vale_so_o_video_e_guarda_a_lista():
    link = interpretar(f"https://www.youtube.com/watch?v={ID}&list={LISTA}&index=3")
    assert (link.tipo, link.id, link.lista) == (VIDEO, ID, LISTA)


@pytest.mark.parametrize("lista", ["RDM4gD1WSo5mA", "WL", "LL", "xx"])
def test_lista_que_nao_da_para_abrir_nao_e_oferecida(lista):
    link = interpretar(f"https://www.youtube.com/watch?v={ID}&list={lista}")
    assert (link.id, link.lista) == (ID, None)


@pytest.mark.parametrize(
    "texto",
    [
        f"https://www.youtube.com/playlist?list={LISTA}",
        f"https://music.youtube.com/playlist?list={LISTA}&si=abc",
        f"https://www.youtube.com/embed/videoseries?list={LISTA}",
    ],
)
def test_playlist(texto):
    link = interpretar(texto)
    assert (link.tipo, link.id) == (PLAYLIST, LISTA)
    assert url_da_playlist(link.id) == f"https://www.youtube.com/playlist?list={LISTA}"


@pytest.mark.parametrize(
    ("texto", "trecho"),
    [
        ("", "Cole um link"),
        ("https://vimeo.com/123456", "não é do YouTube"),
        (f"https://youtube.com.exemplo.net/watch?v={ID}", "não é do YouTube"),
        (f"https://exemplo.net/?u=https://youtube.com/watch?v={ID}", "não é do YouTube"),
        ("https://www.youtube.com/watch?v=curto", "11 caracteres"),
        (f"https://www.youtube.com/watch?v={ID}extra", "11 caracteres"),
        ("https://youtu.be/", "não traz o código"),
        ("https://www.youtube.com/@BlenderOfficial", "não é de um vídeo"),
        ("https://www.youtube.com/playlist?list=WL", "lista pessoal"),
        ("https://www.youtube.com/playlist?list=RDM4gD1WSo5mA", "Mixes"),
        (f"ftp://youtube.com/watch?v={ID}", "não é um link válido"),
        ("https://[youtube.com/watch", "não é um link válido"),
    ],
)
def test_links_recusados_dizem_o_motivo(texto, trecho):
    with pytest.raises(LinkInvalido, match=trecho):
        interpretar(texto)


def test_varios_links_em_texto_corrido():
    texto = f"olha essa https://youtu.be/{ID} e a lista\nhttps://www.youtube.com/playlist?list={LISTA} e de novo youtu.be/{ID}"
    links, erros = interpretar_varios(texto)
    assert [(link.tipo, link.id) for link in links] == [(VIDEO, ID), (PLAYLIST, LISTA)]
    assert erros == []


@pytest.mark.parametrize("separador", [", ", ",", "; ", ";", "\n", "\t", ".\n"])
def test_varios_links_com_qualquer_separador(separador):
    links, erros = interpretar_varios(separador.join([f"https://youtu.be/{ID}?si=abc", "https://youtu.be/outro_video"]))
    assert ([link.id for link in links], erros) == ([ID, "outro_video"], [])


@pytest.mark.parametrize("texto", ["Canção Exemplo - YouTube", "Achei no youtube: ", "youtube music", "canal @youtube"])
def test_falar_do_youtube_nao_e_link_errado(texto):
    links, erros = interpretar_varios(f"{texto} https://youtu.be/{ID}")
    assert ([link.id for link in links], erros) == ([ID], [])


def test_varios_links_aponta_o_que_nao_serve():
    links, erros = interpretar_varios(f"https://vimeo.com/1 https://youtu.be/{ID}")
    assert [link.id for link in links] == [ID]
    assert len(erros) == 1 and "vimeo" in erros[0]


def test_texto_sem_link_nenhum():
    assert interpretar_varios("uma música qualquer") == ([], ["Cole um link do YouTube."])


@pytest.mark.parametrize("ruim", ["", "../../etc", f"{ID}&x=1", f"{ID}\n"])
def test_id_malformado_nunca_vira_url(ruim):
    with pytest.raises(LinkInvalido):
        url_do_video(ruim)
