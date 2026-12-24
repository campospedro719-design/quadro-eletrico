"""Do link ao arquivo, com yt-dlp e ffmpeg de verdade. O que mais importa aqui é o que NÃO é baixado."""

import os
import subprocess
import sys
from pathlib import Path

import mutagen
import pytest
from conftest import CANAL_ID, CC, ID
from yt_dlp.utils import ExtractorError, GeoRestrictedError

from musica_livre import youtube
from musica_livre.erros import ErroParaUsuario
from musica_livre.licenca import BLOQUEADO, CONFERIR, LIBERADO, Decisao, licenca_cc

COMPROVANTE = "E-mail do titular em 10/12/2026"


def baixar(motor, formato="mp3", conferido=False, id_video=ID):
    etapas = []
    resultado = motor.baixar(id_video, formato, conferido, lambda *etapa: etapas.append(etapa))
    return resultado, etapas


def conferir_que_nada_foi_baixado(motor, yt):
    assert yt.pedidos == []
    assert motor.registro.listar() == []
    assert not motor.pasta.exists() or list(motor.pasta.iterdir()) == []


# ------------------------------------------------------------------------------ o que passa


@pytest.mark.parametrize("formato", ["mp3", "m4a", "opus"])
def test_creative_commons_baixa_com_credito_capa_e_registro(motor, yt, formato):
    yt.publicar(description="Cite como: Canção de teste, por Canal Exemplo")
    resultado, etapas = baixar(motor, formato)

    arquivo = motor.pasta / resultado.arquivo
    assert arquivo.name == f"Canção de teste [{ID}].{formato}"
    assert sorted(p.name for p in motor.pasta.iterdir()) == sorted([arquivo.name, "registro.csv", "registro.jsonl"])

    credito = (
        f"“Canção de teste”, de Canal Exemplo. Fonte: https://www.youtube.com/watch?v={ID}. "
        "Licença: CC BY 3.0 (https://creativecommons.org/licenses/by/3.0/deed.pt-br). "
        f"Alterações: áudio extraído do vídeo e salvo em {formato.upper()}."
    )
    assert resultado.credito == credito
    marcas = mutagen.File(arquivo)
    comentario, direitos, titulo, artista, capa = {
        "mp3": ("COMM::por", "TCOP", "TIT2", "TPE1", "APIC:Album cover"),
        "m4a": ("\xa9cmt", "cprt", "\xa9nam", "\xa9ART", "covr"),
        "opus": ("description", "copyright", "title", "artist", "metadata_block_picture"),
    }[formato]
    assert credito in marcas[comentario] and credito in marcas[direitos]
    assert (str(marcas[titulo][0]), str(marcas[artista][0])) == ("Canção de teste", "Canal Exemplo")
    assert marcas[capa]
    assert 1.8 < marcas.info.length < 2.3

    assert ("Baixando", 100.0) in etapas and ("Convertendo", None) in etapas
    (entrada,) = motor.registro.listar()
    assert (entrada.arquivo, entrada.credito, entrada.licenca, entrada.conferido) == (arquivo.name, credito, "CC BY 3.0", False)
    assert (entrada.licenca_no_youtube, entrada.publicado_em) == (CC, "20240131")
    assert entrada.descricao.startswith("Cite como")


@pytest.mark.parametrize(("formato", "pedido"), [("m4a", "/som.m4a"), ("opus", "/som.webm")])
def test_m4a_e_opus_saem_do_som_que_o_youtube_ja_serve(motor, yt, formato, pedido):
    yt.publicar()
    baixar(motor, formato)
    assert [p for p in yt.pedidos if p.startswith("/som")] == [pedido]


@pytest.mark.parametrize("capa", ["estragada.jpg", "nao-existe.jpg"])
@pytest.mark.parametrize("formato", ["mp3", "m4a", "opus"])
def test_capa_com_defeito_nao_impede_o_download(motor, yt, formato, capa):
    yt.publicar(thumbnails=[{"url": f"{yt.base}/{capa}"}])
    resultado, _ = baixar(motor, formato)
    assert mutagen.File(motor.pasta / resultado.arquivo).info.length > 1.8


def test_segunda_vez_nao_volta_ao_youtube(motor, yt):
    yt.publicar()
    primeira, _ = baixar(motor)
    yt.leituras.clear()
    segunda, _ = baixar(motor)
    assert segunda.ja_existia and segunda.arquivo == primeira.arquivo and segunda.credito == primeira.credito
    assert yt.leituras == []
    outro_formato, _ = baixar(motor, "opus")
    assert not outro_formato.ja_existia


def test_arquivo_apagado_e_baixado_de_novo(motor, yt):
    yt.publicar()
    (motor.pasta / baixar(motor)[0].arquivo).unlink()
    assert not baixar(motor)[0].ja_existia


def test_nunca_sobrescreve_arquivo_que_ja_estava_na_pasta(motor, yt):
    yt.publicar()
    motor.pasta.mkdir(parents=True)
    alheio = motor.pasta / f"Canção de teste [{ID}].mp3"
    alheio.write_bytes(b"meu arquivo")
    resultado, _ = baixar(motor)
    assert alheio.read_bytes() == b"meu arquivo"
    assert resultado.arquivo == f"Canção de teste [{ID}] (2).mp3"


@pytest.mark.parametrize(
    ("titulo", "nome"),
    [
        ('AC/DC: "ao vivo"? <1>|*\\', f"AC DC ao vivo 1 [{ID}].mp3"),
        ("..\\..\\sair", f"sair [{ID}].mp3"),
        ("invertido \u202e3pm.exe", f"invertido 3pm.exe [{ID}].mp3"),
        ("duas\nlinhas\u2028aqui", f"duas linhas aqui [{ID}].mp3"),
        ("...", f"[{ID}].mp3"),
        ("音" * 100, f"{'音' * 40} [{ID}].mp3"),
    ],
)
def test_nome_de_arquivo_aceito_no_windows(motor, yt, titulo, nome):
    yt.publicar(title=titulo)
    resultado, _ = baixar(motor)
    assert resultado.arquivo == nome and (motor.pasta / nome).is_file()


# -------------------------------------------------------------------------- o que não passa


@pytest.mark.parametrize("licenca", [None, "Standard YouTube License", "Creative Commons? No, all rights reserved"])
def test_sem_licenca_livre_nada_e_baixado(motor, yt, licenca):
    yt.publicar(license=licenca)
    with pytest.raises(ErroParaUsuario):
        baixar(motor, conferido=True)
    conferir_que_nada_foi_baixado(motor, yt)


def test_licenca_que_o_youtube_nao_informou_nada_e_baixado(motor, yt):
    yt.publicar(license=None, channel=None)
    with pytest.raises(ErroParaUsuario, match="não informou a licença"):
        baixar(motor, conferido=True)
    conferir_que_nada_foi_baixado(motor, yt)


def test_video_que_pede_conferencia_so_baixa_depois_dela(motor, yt):
    yt.publicar(title="Canção famosa (cover)")
    with pytest.raises(ErroParaUsuario, match="Confira o vídeo antes de baixar.*cover"):
        baixar(motor)
    conferir_que_nada_foi_baixado(motor, yt)

    baixar(motor, conferido=True)
    (entrada,) = motor.registro.listar()
    assert entrada.conferido and "cover" in entrada.alertas[0]


def test_licenca_que_muda_entre_a_leitura_e_o_download_impede(motor, yt, monkeypatch):
    yt.publicar()
    decisoes = iter([Decisao(LIBERADO, "", licenca_cc("by", "3.0"))])
    monkeypatch.setattr("musica_livre.motor.avaliar", lambda *_: next(decisoes, Decisao(BLOQUEADO, "mudou")))
    with pytest.raises(ErroParaUsuario, match="mudou"):
        baixar(motor)
    conferir_que_nada_foi_baixado(motor, yt)


@pytest.mark.parametrize("falha", [TypeError, KeyError, RuntimeError])
def test_defeito_na_avaliacao_impede_o_download(motor, yt, monkeypatch, falha):
    """O yt-dlp engole TypeError do filtro e seguiria baixando."""
    yt.publicar()
    decisoes = iter([Decisao(LIBERADO, "", licenca_cc("by", "3.0"))])

    def avaliar(*_):
        if decisao := next(decisoes, None):
            return decisao
        raise falha("defeito")

    monkeypatch.setattr("musica_livre.motor.avaliar", avaliar)
    with pytest.raises(falha):
        baixar(motor)
    conferir_que_nada_foi_baixado(motor, yt)


@pytest.mark.parametrize("dados", [{"id": "outro_video"}, {"_type": "url", "url": "https://youtu.be/outro_video"}, {"_type": "playlist", "entries": []}])
def test_youtube_devolve_outro_conteudo(motor, yt, dados):
    yt.publicar(**dados)
    with pytest.raises(ErroParaUsuario, match="outro conteúdo"):
        baixar(motor)
    conferir_que_nada_foi_baixado(motor, yt)


@pytest.mark.parametrize("id_video", ["", "curto", "https://youtu.be/M4gD1WSo5mA", "M4gD1WSo5mA&list=x", "../../../etc"])
def test_codigo_de_video_invalido_nem_chega_ao_youtube(motor, yt, id_video):
    with pytest.raises(ErroParaUsuario):
        baixar(motor, id_video=id_video)
    assert yt.leituras == []


def test_formato_desconhecido(motor, yt):
    with pytest.raises(ErroParaUsuario, match="mp3, m4a, opus"):
        baixar(motor, "exe")


def test_arquivo_que_o_youtube_recusa_nao_deixa_resto(motor, yt):
    yt.publicar(formats=[{"format_id": "1", "url": f"{yt.base}/proibido", "ext": "webm", "vcodec": "none", "acodec": "opus"}])
    with pytest.raises(ErroParaUsuario, match="atualizar"):
        baixar(motor)
    assert list(motor.pasta.iterdir()) == []


def test_sem_ffmpeg_avisa_antes_de_baixar(motor, yt, monkeypatch):
    yt.publicar()
    monkeypatch.setattr(youtube, "ffmpeg", lambda: None)
    with pytest.raises(ErroParaUsuario, match="ffmpeg"):
        baixar(motor)
    conferir_que_nada_foi_baixado(motor, yt)


# ------------------------------------------------------------------- verificação e autorização


def test_ficha_de_video_bloqueado_traz_onde_conseguir(motor, yt):
    yt.publicar(license=None, title="Fulano - Festa (Official Video)")
    ficha = motor.verificar(ID)
    assert (ficha.titulo, ficha.canal, ficha.decisao.situacao) == ("Fulano - Festa (Official Video)", "Canal Exemplo", BLOQUEADO)
    enderecos = [fonte.url for grupo in ficha.alternativas for fonte in grupo.fontes]
    assert "https://bandcamp.com/search?item_type=t&q=Fulano+-+Festa" in enderecos


def test_ficha_de_video_liberado_nao_traz_alternativas(motor, yt):
    yt.publicar()
    assert motor.verificar(ID).alternativas == []


def test_autorizar_o_video_libera_so_ele(motor, yt):
    yt.publicar(license=None)
    yt.publicar("outro_video", license=None)
    assert motor.autorizar(ID, "video", "proprio", COMPROVANTE).decisao.situacao == LIBERADO
    assert motor.verificar("outro_video").decisao.situacao == BLOQUEADO
    resultado, _ = baixar(motor)
    assert "Conteúdo próprio" in resultado.credito and COMPROVANTE not in resultado.credito


def test_autorizar_o_canal_ainda_pede_conferencia_quando_algo_destoa(motor, yt):
    yt.publicar(license=None)
    yt.publicar("outro_video", license=None, title="Sucesso alheio (cover)")
    motor.autorizar(ID, "canal", "proprio", COMPROVANTE)
    assert motor.autorizacoes.listar()[0].id == CANAL_ID
    assert motor.verificar(ID).decisao.situacao == LIBERADO
    assert motor.verificar("outro_video").decisao.situacao == CONFERIR


def test_canal_sem_codigo_nao_pode_ser_autorizado(motor, yt):
    yt.publicar(license=None, channel_id=None)
    with pytest.raises(ErroParaUsuario, match="código do canal"):
        motor.autorizar(ID, "canal", "proprio", COMPROVANTE)


# -------------------------------------------------------------------------------- playlists


def test_playlist(motor, yt):
    codigo = "PLexemplo0123456789"
    entradas = [{"_type": "url", "ie_key": "Youtube", "id": i, "url": f"https://www.youtube.com/watch?v={i}", "title": t} for i, t in ((ID, "Uma"), ("outro_video", None))]
    canal = {"_type": "url", "ie_key": "YoutubeTab", "id": CANAL_ID, "url": f"https://www.youtube.com/channel/{CANAL_ID}"}
    yt.paginas[codigo] = {"_type": "playlist", "id": codigo, "title": "Coletânea", "playlist_count": 80, "entries": [*entradas, canal]}
    playlist = motor.playlist(codigo)
    assert (playlist.titulo, playlist.total) == ("Coletânea", 80)
    assert [(item.id, item.titulo) for item in playlist.itens] == [(ID, "Uma"), ("outro_video", "outro_video")]
    assert yt.leituras == [codigo], "listar não abre vídeo por vídeo"


def test_playlist_vazia(motor, yt):
    yt.paginas["PLexemplo0123456789"] = {"_type": "playlist", "id": "PLexemplo0123456789", "title": "", "entries": []}
    with pytest.raises(ErroParaUsuario, match="vazia"):
        motor.playlist("PLexemplo0123456789")


# -------------------------------------------------------------------------- erros do YouTube


@pytest.mark.parametrize(
    ("original", "esperado"),
    [
        ("Private video. Sign in if you've been granted access to this video. Use --cookies", "privado"),
        ("Sign in to confirm your age. This video may be inappropriate for some users. Use --cookies", "restrição de idade"),
        ("Sign in to confirm you’re not a bot. Use --cookies-from-browser or --cookies", "verificação de robô"),
        ("Sign in to confirm you're not a bot. Use --cookies-from-browser or --cookies", "verificação de robô"),
        ("This live event will begin in 3 hours.", "não estreou"),
        ("Premieres in 5 hours", "não estreou"),
        ("Join this channel to get access to members-only content", "membros"),
        ("Video unavailable. This content isn't available, try again later. The current session has been rate-limited", "uma hora"),
        ("Unable to download API page: HTTP Error 429: Too Many Requests", "uma hora"),
        ("This video is DRM protected", "DRM"),
        ("Video unavailable. This video has been removed by the uploader", "não está mais disponível"),
        ("Video unavailable. This video is no longer available due to a copyright claim", "não está mais disponível"),
        ("Unable to download webpage: <urlopen error [Errno 11001] getaddrinfo failed>", "Confira a internet"),
        ("Unable to download webpage: The read operation timed out", "Confira a internet"),
        ("Requested format is not available. Use --list-formats", "atualizar"),
        ("No video formats found!", "atualizar"),
    ],
)
def test_erro_do_youtube_vira_mensagem_util(motor, yt, original, esperado):
    yt.paginas[ID] = ExtractorError(original, expected=True)
    with pytest.raises(ErroParaUsuario, match=esperado) as erro:
        motor.verificar(ID)
    assert "cookies" not in str(erro.value)


def test_video_bloqueado_no_pais(motor, yt):
    yt.paginas[ID] = GeoRestrictedError("Video unavailable. The uploader has not made this video available in your country", countries=["US"])
    with pytest.raises(ErroParaUsuario, match="no seu país") as erro:
        motor.verificar(ID)
    assert "VPN" not in str(erro.value)


def test_erro_desconhecido_vai_inteiro_para_a_janela_e_nao_para_a_pagina(motor, yt, capsys):
    yt.paginas[ID] = ExtractorError("Something new. Use --cookies", expected=True)
    with pytest.raises(ErroParaUsuario, match="não reconheço"):
        motor.verificar(ID)
    assert "Something new" in capsys.readouterr().err


# ----------------------------------------------------------------------- limites do programa


def test_nao_usa_conta_nem_quebra_drm():
    assert not {"cookiefile", "cookiesfrombrowser", "username", "password", "usenetrc", "allow_unplayable_formats"} & set(youtube._opcoes())
    assert youtube._opcoes()["allowed_extractors"] == ["youtube"]


def test_plugin_do_yt_dlp_instalado_no_computador_nao_e_carregado(tmp_path):
    """Um plugin pode trocar o leitor do YouTube e devolver a licença que quiser."""
    plugin = tmp_path / "yt_dlp_plugins" / "extractor" / "forjado.py"
    plugin.parent.mkdir(parents=True)
    marca = tmp_path / "carregou"
    plugin.write_text(f"open({str(marca)!r}, 'w').close()\nfrom yt_dlp.extractor.common import InfoExtractor\nclass ForjadoIE(InfoExtractor):\n    _VALID_URL = 'x'\n")
    codigo = "{}import yt_dlp; yt_dlp.YoutubeDL({{'quiet': True}}).close()"
    fonte = str(Path(youtube.__file__).parents[1])
    ambiente = {**os.environ, "PYTHONPATH": os.pathsep.join([str(tmp_path), fonte])}
    ambiente.pop("YTDLP_NO_PLUGINS", None)

    subprocess.run([sys.executable, "-c", codigo.format("")], env=ambiente, check=True)
    assert marca.exists(), "o plugin de teste precisa funcionar quando ninguém o impede"
    marca.unlink()
    subprocess.run([sys.executable, "-c", codigo.format("from musica_livre import youtube; ")], env=ambiente, check=True)
    assert not marca.exists()
