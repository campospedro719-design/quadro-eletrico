"""Interpreta o link colado pelo usuário.

O endereço é sempre reconstruído a partir do ID. Parâmetros de rastreio, de lista
e de horário que vieram no texto original não chegam ao motor de download.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import parse_qs, urlsplit

from .erros import ErroParaUsuario

VIDEO = "video"
PLAYLIST = "playlist"

_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "music.youtube.com",
    "youtube-nocookie.com",
    "www.youtube-nocookie.com",
}
_HOSTS_CURTOS = {"youtu.be", "www.youtu.be"}

# O que uma frase ou mensagem põe em volta do link, inclusive caracteres invisíveis que vêm na cópia.
_EM_VOLTA = " \t\r\n<>()[]{}\"'“”‘’.,;:!?…*\u200b\u200c\u200d\u200e\u200f\u2060\ufeff"

_ID_VIDEO = re.compile(r"[0-9A-Za-z_-]{11}")
_ID_PLAYLIST = re.compile(r"[0-9A-Za-z_-]{12,80}")

# /shorts/ID, /live/ID, /embed/ID, /v/ID
_CAMINHOS_DE_VIDEO = {"shorts", "live", "embed", "v"}

# Listas que só existem dentro da conta de quem está logado.
_LISTAS_PESSOAIS = {"WL": "Assistir mais tarde", "LL": "Vídeos marcados com Gostei", "LM": "Músicas marcadas com Gostei"}


class LinkInvalido(ErroParaUsuario):
    """O texto não é um link de vídeo ou de playlist do YouTube."""


@dataclass(frozen=True)
class Link:
    tipo: str
    id: str
    lista: str | None = None
    """Playlist que veio junto no link de um vídeo (`watch?v=...&list=...`)."""


def id_de_video_valido(texto: str) -> bool:
    return bool(_ID_VIDEO.fullmatch(texto))


def url_do_video(id_video: str) -> str:
    if not id_de_video_valido(id_video):
        raise LinkInvalido(f"Código de vídeo inválido: {id_video!r}.")
    return f"https://www.youtube.com/watch?v={id_video}"


def url_da_playlist(id_playlist: str) -> str:
    if not _ID_PLAYLIST.fullmatch(id_playlist):
        raise LinkInvalido(f"Código de playlist inválido: {id_playlist!r}.")
    return f"https://www.youtube.com/playlist?list={id_playlist}"


def interpretar(texto: str) -> Link:
    """Converte um link do YouTube em `Link`. Levanta `LinkInvalido` com o motivo."""
    texto = texto.strip(_EM_VOLTA)
    if not texto:
        raise LinkInvalido("Cole um link do YouTube.")
    if "://" not in texto:
        texto = "https://" + texto

    try:
        partes = urlsplit(texto)
        host = (partes.hostname or "").rstrip(".")
    except ValueError:
        raise LinkInvalido("Isto não é um link válido.") from None
    if partes.scheme not in ("http", "https"):
        raise LinkInvalido("Isto não é um link válido.")

    caminho = [p for p in partes.path.split("/") if p]
    parametros = parse_qs(partes.query)
    lista = _lista_publica(parametros.get("list", [""])[0])

    if host in _HOSTS_CURTOS:
        return _video(caminho[0] if caminho else "", lista)
    if host not in _HOSTS:
        raise LinkInvalido("O link não é do YouTube.")

    if caminho and caminho[0] == "watch":
        codigo = parametros.get("v", [""])[0] or (caminho[1] if len(caminho) > 1 else "")
        return _video(codigo, lista)
    if len(caminho) > 1 and caminho[0] in _CAMINHOS_DE_VIDEO and caminho[1] != "videoseries":
        return _video(caminho[1], lista)
    if "list" in parametros:
        return _playlist(parametros["list"][0])

    raise LinkInvalido("Este link do YouTube não é de um vídeo nem de uma playlist. Abra a música e copie o link dela.")


def interpretar_varios(texto: str) -> tuple[list[Link], list[str]]:
    """Separa os links de um texto livre. Devolve (links sem repetição, erros).

    Palavras soltas ao redor dos links são ignoradas; só vira erro o que parece link
    e não serve, ou o texto inteiro quando não há link nenhum.
    """
    links: list[Link] = []
    erros: list[str] = []
    vistos: set[tuple[str, str]] = set()
    for pedaco in re.split(r"[\s,;]+", texto):
        try:
            link = interpretar(pedaco)
        except LinkInvalido as erro:
            if "://" in pedaco or re.search(r"youtu\.be|youtube(?:-nocookie)?\.com", pedaco, re.I):
                erros.append(f"{pedaco}: {erro}")
            continue
        if (link.tipo, link.id) not in vistos:
            vistos.add((link.tipo, link.id))
            links.append(link)
    if not links and not erros:
        erros.append("Cole um link do YouTube.")
    return links, erros


def _video(codigo: str, lista: str | None) -> Link:
    if not codigo:
        raise LinkInvalido("O link não traz o código do vídeo.")
    if not id_de_video_valido(codigo):
        raise LinkInvalido("O link parece cortado: o código do vídeo tem sempre 11 caracteres. Copie de novo.")
    return Link(VIDEO, codigo, lista)


def _playlist(codigo: str) -> Link:
    if codigo in _LISTAS_PESSOAIS:
        raise LinkInvalido(
            f"“{_LISTAS_PESSOAIS[codigo]}” é uma lista pessoal e exige login. Cole os links das músicas ou use uma playlist pública."
        )
    if codigo.startswith("RD"):
        raise LinkInvalido("Mixes são montados na hora para cada pessoa. Cole os links das músicas ou use uma playlist pública.")
    if not _ID_PLAYLIST.fullmatch(codigo):
        raise LinkInvalido("O link da playlist parece cortado. Copie de novo.")
    return Link(PLAYLIST, codigo)


def _lista_publica(codigo: str) -> str | None:
    try:
        return _playlist(codigo).id
    except LinkInvalido:
        return None
