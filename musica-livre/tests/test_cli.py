import pytest
from conftest import ID
from yt_dlp.utils import ExtractorError

from musica_livre import cli, diagnostico
from musica_livre.registro import Registro

LINK = f"https://youtu.be/{ID}?si=rastreio"
OUTRO = "https://www.youtube.com/watch?v=outro_video"


@pytest.fixture
def rodar(tmp_path, capsys):
    def rodar(*argumentos):
        codigo = cli.main(["--pasta", str(tmp_path / "musicas"), *argumentos])
        saida = capsys.readouterr()
        return codigo, saida.out, saida.err

    rodar.pasta = tmp_path / "musicas"
    return rodar


def test_verificar_mostra_a_licenca_e_nao_baixa(rodar, yt):
    yt.publicar()
    codigo, saida, _ = rodar("verificar", LINK)
    assert codigo == 0
    assert "LIBERADA: O canal marcou o vídeo como Creative Commons." in saida
    assert "https://creativecommons.org/licenses/by/3.0/deed.pt-br" in saida
    assert yt.pedidos == []


def test_verificar_bloqueada_sai_com_erro_e_mostra_alternativas(rodar, yt):
    yt.publicar(license=None)
    codigo, saida, _ = rodar("verificar", LINK)
    assert codigo == 1
    assert "BLOQUEADA" in saida and "Comprar o arquivo:" in saida and "bandcamp.com" in saida


def test_baixar_varios_segue_depois_de_um_bloqueado(rodar, yt):
    yt.publicar(license=None)
    yt.publicar("outro_video", title="Livre")
    codigo, saida, erros = rodar("baixar", "--formato", "opus", LINK, OUTRO, "https://exemplo.net/x")
    assert codigo == 1
    assert "Não baixou: Licença padrão do YouTube" in saida
    assert "Baixada: Livre [outro_video].opus" in saida and "2 não baixaram." in saida
    assert "Ignorado: https://exemplo.net/x: O link não é do YouTube." in erros
    assert [e.id for e in Registro(rodar.pasta).listar()] == ["outro_video"]


def test_baixar_o_que_pede_conferencia(rodar, yt):
    yt.publicar(title="Canção (cover)")
    codigo, saida, _ = rodar("baixar", LINK)
    assert codigo == 1 and "repita o comando com --conferi" in saida
    codigo, saida, _ = rodar("baixar", "--conferi", LINK)
    assert codigo == 0 and "--conferi" not in saida


def test_video_com_defeito_nao_abandona_os_seguintes(rodar, yt, monkeypatch):
    yt.publicar()
    yt.publicar("outro_video", title="Livre")
    original = cli.Motor.baixar

    def baixar(motor, id_video, *resto):
        if id_video == ID:
            raise RuntimeError("defeito")
        return original(motor, id_video, *resto)

    monkeypatch.setattr(cli.Motor, "baixar", baixar)
    codigo, saida, erros = rodar("baixar", LINK, OUTRO)
    assert codigo == 1 and "Não baixou: defeito" in saida and "Baixada: Livre" in saida
    assert "RuntimeError" in erros


def test_playlist_que_nao_abre_nao_abandona_os_outros_links(rodar, yt):
    yt.publicar()
    yt.publicar("outro_video")
    yt.paginas["PLprivada0123456789"] = ExtractorError("This playlist is private", expected=True)
    lista = "https://www.youtube.com/playlist?list=PLprivada0123456789"
    for comando in ("verificar", "baixar"):
        codigo, saida, erros = rodar(comando, LINK, lista, OUTRO)
        assert codigo == 1
        assert f"youtu.be/{ID}" in saida.replace("www.youtube.com/watch?v=", "youtu.be/") and "outro_video" in saida
        assert f"Ignorado: {lista}: A playlist não existe ou não é pública." in erros
    assert len(Registro(rodar.pasta).listar()) == 2


def test_pasta_pode_vir_depois_do_comando(tmp_path, yt):
    yt.publicar()
    assert cli.main(["baixar", LINK, "--pasta", str(tmp_path / "outra")]) == 0
    assert (tmp_path / "outra" / "registro.csv").is_file()


@pytest.mark.parametrize("argumentos", [["baixar", LINK, "--pasta", 'E:"'], ["--pasta", f'E:" baixar {LINK}']])
def test_barra_no_fim_da_pasta_explica_o_que_escrever(capsys, argumentos):
    """No Windows, "E:\\" entre aspas chega assim: a barra anula a aspa que fecharia."""
    with pytest.raises(SystemExit) as saida:
        cli.main(argumentos)
    assert saida.value.code == 2 and r'escreva duas barras no fim da pasta: "E:\\"' in capsys.readouterr().err


def test_pasta_indisponivel_vira_uma_linha_e_nao_um_traceback(tmp_path, yt, capsys):
    yt.publicar(license=None)
    (tmp_path / "arquivo").touch()
    base = ["--pasta", str(tmp_path / "arquivo" / "musicas"), "autorizar", LINK, "--fundamento", "proprio", "--comprovante", "Gravação minha"]
    assert cli.main(base) == 1
    assert capsys.readouterr().err.startswith("Erro: ")


def test_playlist_baixa_so_as_livres(rodar, yt):
    yt.publicar()
    yt.publicar("outro_video", license=None)
    entradas = [{"_type": "url", "ie_key": "Youtube", "id": i, "url": f"https://www.youtube.com/watch?v={i}", "title": i} for i in (ID, "outro_video")]
    yt.paginas["PLexemplo0123456789"] = {"_type": "playlist", "id": "PLexemplo0123456789", "title": "Coletânea", "entries": entradas}
    codigo, saida, _ = rodar("baixar", "https://www.youtube.com/playlist?list=PLexemplo0123456789")
    assert codigo == 1 and "Playlist “Coletânea”: 2 de 2 músicas." in saida
    assert [e.id for e in Registro(rodar.pasta).listar()] == [ID]


def test_autorizar_listar_e_baixar(rodar, yt):
    yt.publicar(license=None, title="Minha música")
    assert rodar("autorizar", LINK, "--fundamento", "proprio", "--comprovante", "Gravação minha de 2024")[0] == 0
    assert "Minha música: Conteúdo próprio. Gravação minha de 2024" in rodar("autorizacoes")[1]
    assert rodar("baixar", LINK)[0] == 0
    assert "Minha música [M4gD1WSo5mA].mp3" in rodar("historico")[1]


def test_autorizar_so_alcanca_o_canal_quando_se_pede(rodar, yt):
    yt.publicar(license=None)
    base = ("autorizar", LINK, "--fundamento", "proprio", "--comprovante", "Gravação minha de 2024")
    assert rodar(*base)[0] == 0 and "  canal  " not in rodar("autorizacoes")[1]
    assert rodar(*base, "--canal")[0] == 0 and "  canal  Canal Exemplo" in rodar("autorizacoes")[1]


def test_autorizar_dominio_publico_confere_os_anos(rodar, yt):
    yt.publicar(license=None)
    base = ("autorizar", LINK, "--fundamento", "dominio-publico", "--comprovante", "Catálogo da biblioteca")
    codigo, _, erros = rodar(*base, "--morte-do-autor", "1827", "--ano-da-gravacao", "2015")
    assert codigo == 1 and "gravação ainda é protegida" in erros
    assert rodar(*base, "--morte-do-autor", "1827", "--ano-da-gravacao", "1950")[0] == 0


def test_listas_vazias(rodar):
    assert "Nenhuma autorização" in rodar("autorizacoes")[1]
    assert "Nada baixado" in rodar("historico")[1]


def test_texto_sem_link(rodar):
    codigo, _, erros = rodar("baixar", "qualquer coisa")
    assert codigo == 1 and "Cole um link do YouTube" in erros


def test_diagnostico_sem_rede(rodar, yt):
    codigo, saida, _ = rodar("diagnostico", "--sem-rede")
    assert codigo == 0 and "Tudo certo." in saida
    assert yt.leituras == []


def test_diagnostico_aceita_que_uma_das_referencias_mude(rodar, yt):
    primeira, segunda = diagnostico._REFERENCIAS
    yt.publicar(primeira, license=None)
    yt.publicar(segunda)
    assert rodar("diagnostico")[0] == 0
    yt.publicar(segunda, license=None)
    codigo, saida, _ = rodar("diagnostico")
    assert codigo == 1 and "FALHA  licença lida no YouTube" in saida and "1 problema encontrado." in saida


def test_diagnostico_com_programa_faltando(rodar, monkeypatch):
    monkeypatch.setattr("musica_livre.youtube.deno", lambda: None)
    codigo, saida, _ = rodar("diagnostico", "--sem-rede")
    assert codigo == 1 and "FALHA  O Deno não abriu" in saida
