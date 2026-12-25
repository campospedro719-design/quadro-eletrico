"""Conversa com o YouTube pelo yt-dlp. É o único módulo que conhece o yt-dlp.

Não usa cookies nem login e não baixa conteúdo protegido por DRM. Se o YouTube pedir
verificação, para e avisa.
"""

from __future__ import annotations

import contextlib
import functools
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

os.environ["YTDLP_NO_PLUGINS"] = "1"  # um plugin do yt-dlp instalado no computador poderia forjar a licença

import imageio_ffmpeg
import truststore
import yt_dlp
from mutagen import MutagenError
from mutagen.id3 import COMM, ID3
from yt_dlp.postprocessor import EmbedThumbnailPP, FFmpegExtractAudioPP, FFmpegMetadataPP, FFmpegThumbnailsConvertorPP
from yt_dlp.utils import YoutubeDLError

from . import links
from .erros import ErroParaUsuario

# Antivírus e rede de empresa que filtram o HTTPS registram o certificado deles só no sistema, que o yt-dlp não consulta.
truststore.inject_into_ssl()

Progresso = Callable[[str, "float | None"], None]

FORMATOS = {
    # Seleção do áudio no YouTube e qualidade da conversão. O YouTube já serve AAC e Opus:
    # M4A e Opus saem sem reconverter. MP3 é sempre convertido, na taxa variável mais alta.
    "mp3": ("bestaudio/best", "0"),
    "m4a": ("bestaudio[ext=m4a]/bestaudio/best", "192"),
    "opus": ("bestaudio[acodec=opus]/bestaudio/best", None),
}

PLAYLIST_MAXIMA = 50  # o YouTube limita os pedidos por hora de quem não fez login


@dataclass(frozen=True)
class Item:
    id: str
    titulo: str


@dataclass(frozen=True)
class Playlist:
    titulo: str
    total: int
    itens: list[Item]


def ler(id_video: str) -> dict:
    """Os dados do vídeo como estão agora na página do YouTube."""
    with _traduzindo_erros(), yt_dlp.YoutubeDL(_opcoes()) as ydl:
        return _ler(ydl, id_video)


def ler_playlist(id_playlist: str) -> Playlist:
    opcoes = _opcoes(
        allowed_extractors=["youtube:tab"],
        extract_flat="in_playlist",
        playlistend=PLAYLIST_MAXIMA,
        compat_opts={"no-youtube-unavailable-videos"},
    )
    with _traduzindo_erros(), yt_dlp.YoutubeDL(opcoes) as ydl:
        info = ydl.extract_info(links.url_da_playlist(id_playlist), download=False)
    achados = [e for e in info.get("entries") or [] if e and links.id_de_video_valido(e.get("id") or "")]
    if not achados:
        raise ErroParaUsuario("A playlist está vazia ou não é pública.")
    itens = [Item(e["id"], e.get("title") or e["id"]) for e in achados]
    return Playlist(info.get("title") or "sem título", max(info.get("playlist_count") or 0, len(itens)), itens)


def baixar(id_video: str, formato: str, pasta: Path, liberar: Callable[[dict], str], progredir: Progresso) -> Path:
    """Baixa só o áudio para `pasta`, com capa e crédito gravados, e devolve o arquivo.

    `liberar` recebe os dados do vídeo e devolve o crédito, ou levanta ErroParaUsuario. É chamada
    logo depois da leitura e outra vez quando o yt-dlp já sabe o que vai baixar.
    """
    recusas: list[Exception] = []

    def trava(info: dict, *, incomplete: bool | set) -> str | None:
        # O yt-dlp engole algumas exceções daqui e seguiria baixando: só o texto devolvido impede.
        try:
            _conferir_identidade(info, id_video)
            liberar(info)
        except Exception as erro:
            recusas.append(erro)
            return "recusado"
        return None

    def acompanhar(dados: dict) -> None:
        if dados["status"] == "finished":
            progredir("Convertendo" if formato == "mp3" else "Finalizando", None)
            return
        total = dados.get("total_bytes") or dados.get("total_bytes_estimate")
        progredir("Baixando", min(100.0, 100 * (dados.get("downloaded_bytes") or 0) / total) if total else None)

    origem, qualidade = FORMATOS[formato]
    opcoes = _opcoes(
        format=origem,
        final_ext=formato,
        match_filter=trava,
        progress_hooks=[acompanhar],
        ffmpeg_location=ffmpeg(),
        paths={"home": str(pasta)},
        outtmpl={"default": "%(id)s.%(ext)s"},
        writethumbnail=True,
    )
    with _traduzindo_erros(), yt_dlp.YoutubeDL(opcoes) as ydl:
        ydl.add_post_processor(_ConverterCapa(ydl, format="jpg"), when="before_dl")
        ydl.add_post_processor(FFmpegExtractAudioPP(ydl, preferredcodec=formato, preferredquality=qualidade))
        ydl.add_post_processor(FFmpegMetadataPP(ydl, add_metadata=True, add_chapters=False, add_infojson=False))
        ydl.add_post_processor(_EmbutirCapa(ydl))
        info = _ler(ydl, id_video)
        credito = liberar(info)
        # Sem o campo vazio, o yt-dlp grava como gênero da música as dezenas de palavras-chave do vídeo.
        marcas = {"meta_comment": credito, "meta_copyright": credito, "meta_genre": ""}
        final = ydl.process_ie_result({**info, **marcas}, download=True)
    if recusas:
        raise recusas[0]

    feitos = [Path(feito["filepath"]) for feito in (final or {}).get("requested_downloads") or []]
    if len(feitos) != 1 or feitos[0].suffix != f".{formato}" or not feitos[0].is_file() or not feitos[0].stat().st_size:
        raise ErroParaUsuario("O download terminou sem produzir o arquivo esperado. Tente de novo ou use outro formato.")
    if formato == "mp3":
        with _traduzindo_erros():
            _mostrar_credito_no_mp3(feitos[0], credito)
    return feitos[0]


def _ler(ydl: yt_dlp.YoutubeDL, id_video: str) -> dict:
    info = ydl.extract_info(links.url_do_video(id_video), download=False, process=False)
    _conferir_identidade(info, id_video)
    return info


def _conferir_identidade(info: dict | None, id_video: str) -> None:
    """Sem isto, a licença avaliada poderia ser de um vídeo e o arquivo baixado, de outro."""
    if not info or info.get("_type", "video") != "video" or info.get("extractor") != "youtube" or info.get("id") != id_video:
        raise ErroParaUsuario("O YouTube devolveu outro conteúdo no lugar deste vídeo. Nada foi baixado.")


def _mostrar_credito_no_mp3(arquivo: Path, credito: str) -> None:
    """O ffmpeg grava o comentário do MP3 em um campo que o Windows e os tocadores não mostram."""
    marcas = ID3(arquivo, load_v1=False)
    marcas.delall("TXXX:comment")
    marcas.add(COMM(encoding=1, lang="por", desc="", text=credito))
    marcas.update_to_v23()  # a versão que o Windows lê
    marcas.save(arquivo, v2_version=3)


def _opcoes(**proprias) -> dict:
    opcoes = {
        "allowed_extractors": ["youtube"],
        "noplaylist": True,
        "geo_bypass": False,
        "logger": _Mudo(),
        "quiet": True,
        "noprogress": True,
        "color": "never",
        "cachedir": str(Path.home() / ".musica-livre" / "cache"),
        "socket_timeout": 20,
        "retries": 5,
        "fragment_retries": 5,
        "skip_unavailable_fragments": False,  # o padrão entrega a música cortada, sem avisar
        "file_access_retries": 20,  # o antivírus segura por instantes o arquivo recém-baixado
        "retry_sleep_functions": {"file_access": 0.2},
        **proprias,
    }
    if deno():
        opcoes["js_runtimes"] = {"deno": {"path": deno()}}
    return opcoes


class _Mudo:
    """Os avisos do yt-dlp são para quem usa o yt-dlp. O que interessa aqui chega como exceção."""

    def debug(self, texto: str) -> None: ...
    info = warning = error = debug


class _CapaOpcional:
    """Capa com defeito não pode derrubar o download da música."""

    def run(self, info: dict) -> tuple[list, dict]:
        try:
            return super().run(info)
        except Exception:  # do ffmpeg, do mutagen ou do disco: tanto faz
            return [], info


class _ConverterCapa(_CapaOpcional, FFmpegThumbnailsConvertorPP):
    pass


class _EmbutirCapa(_CapaOpcional, EmbedThumbnailPP):
    pass


# ---------------------------------------------------------------------- programas auxiliares


@functools.cache
def ffmpeg() -> str | None:
    """Caminho do ffmpeg que abre neste computador."""
    try:
        return shutil.which(imageio_ffmpeg.get_ffmpeg_exe())
    except RuntimeError:
        return None


@functools.cache
def deno() -> str | None:
    """Caminho do Deno, que o yt-dlp usa para executar o código da página do YouTube."""
    candidatos = [shutil.which("deno")]  # o instalado à parte: não há pacote para Windows ARM
    with contextlib.suppress(ImportError, FileNotFoundError):
        from deno import find_deno_bin

        candidatos.insert(0, find_deno_bin())
    for caminho in filter(None, candidatos):
        with contextlib.suppress(OSError, subprocess.SubprocessError):
            subprocess.run([caminho, "--version"], check=True, capture_output=True, timeout=60)
            return caminho
    return None


def problemas() -> list[str]:
    faltas = []
    if not ffmpeg():
        faltas.append("O ffmpeg não abriu neste computador, e sem ele não há conversão. O Windows ou o antivírus pode ter bloqueado o arquivo.")
    if not deno():
        faltas.append("O Deno não abriu neste computador. Sem ele o YouTube recusa parte dos downloads. Instale por https://deno.com e abra o programa de novo.")
    return faltas


# --------------------------------------------------------------------------- mensagens de erro

_ARQUIVO_PRESO = "Outro programa, talvez o antivírus, está segurando o arquivo. Tente de novo."

# A ordem importa: "Video unavailable" acompanha quase todos os outros motivos.
_ERROS = (
    (r"private video|video is private", "O vídeo é privado."),
    (r"confirm your age|age.restricted", "O YouTube exige login para este vídeo, por restrição de idade. Este programa não usa login."),
    (r"not a bot|captcha", "O YouTube pediu uma verificação de robô para a sua rede. Espere algumas horas ou tente em outra internet."),
    (r"will begin in|premieres in", "O vídeo ainda não estreou."),
    (r"who has blocked it", "O dono dos direitos bloqueou o vídeo por direitos autorais, no seu país ou em todos."),
    (r"in your country", "O canal não liberou o vídeo no seu país."),
    (r"join this channel|members.only", "O vídeo é só para membros do canal."),
    (r"try again later|rate.limit|error 429|too many requests", "O YouTube limitou os pedidos da sua rede. Espere cerca de uma hora e tente de novo."),
    (r"drm protected", "O vídeo tem proteção contra cópia (DRM). Este programa não baixa conteúdo protegido."),
    (r"playlist does not exist|does the playlist exist|playlist is private|unviewable", "A playlist não existe ou não é pública."),
    (r"no space left|not enough space", "O disco está cheio."),
    (r"winerror (?:5|32|33)\b|errno 13\b", _ARQUIVO_PRESO),
    (r"unable to continue|content too short|error 404", "O YouTube não entregou o arquivo da música por completo. Tente de novo em alguns minutos."),
    (
        r"certifica|certverification",  # a explicação do Windows vem no idioma dele
        "A conexão com o YouTube não passou na conferência de segurança. Confira a data e a hora do computador. "
        "Se estiverem certas, a causa costuma ser um antivírus ou a rede da empresa que filtra a internet: tente em outra rede.",
    ),
    (
        r"timed out|getaddrinfo|resolve|name resolution|unreachable|connection (?:refused|reset|aborted|broken)|tunnel connection"
        r"|winerror 100\d\d|error 5\d\d|more expected|\[ssl:",
        "Não consegui falar com o YouTube. Confira a internet e tente de novo.",
    ),
    (
        r"any player response|ip is likely being blocked",
        "O YouTube não respondeu ao pedido do vídeo. Pode ser a internet ou o limite de pedidos da sua rede: espere cerca de uma hora. "
        "Se continuar, feche o programa e abra com dois cliques, que ele se atualiza.",
    ),
    (
        r"requested format|no video formats|error 403|needs to be reloaded|failed to extract",
        "O YouTube mudou e a versão instalada do yt-dlp não deu conta. Feche o programa e abra com dois cliques, que ele se atualiza. "
        "Se continuar, espere alguns dias por uma versão nova.",
    ),
    (r"postprocessing|conversion failed", "O download terminou, mas a conversão falhou. Veja se há espaço livre no disco ou tente outro formato."),
    (r"unavailable|not available|isn.t available|no longer available|has been removed|terminated", "O vídeo não está mais disponível no YouTube."),
)


@contextlib.contextmanager
def _traduzindo_erros() -> Iterator[None]:
    """O texto original não vai para a tela: ele sugere enviar cookies da conta e usar VPN."""
    try:
        yield
    except (PermissionError, MutagenError) as erro:
        raise ErroParaUsuario(_ARQUIVO_PRESO) from erro
    except YoutubeDLError as erro:
        original = str(erro)
        for padrao, mensagem in _ERROS:
            if re.search(padrao, original, re.I):
                raise ErroParaUsuario(mensagem) from erro
        print(f"[yt-dlp] {original}", file=sys.stderr)
        raise ErroParaUsuario("O YouTube recusou o pedido por um motivo que não reconheço. O texto original está na janela do programa.") from erro
