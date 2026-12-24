"""Onde conseguir a música legalmente quando o vídeo não pode ser baixado."""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import quote_plus


@dataclass(frozen=True)
class Fonte:
    nome: str
    url: str


@dataclass(frozen=True)
class Grupo:
    nome: str
    fontes: list[Fonte]


_ARCHIVE = "https://archive.org/search?and%5B%5D=mediatype%3A%22audio%22&and%5B%5D=collection%3A%22netlabels%22&query="
_GRUPOS = {
    "Grátis, com a licença na página (confira antes de usar)": {
        "YouTube só com Creative Commons": "https://www.youtube.com/results?sp=EgIwAQ%253D%253D&search_query=",
        "Free Music Archive": "https://freemusicarchive.org/search/?quicksearch=",
        "Internet Archive": _ARCHIVE,
    },
    "Comprar o arquivo": {
        "iTunes Store": "https://music.apple.com/br/search?term=",
        "Bandcamp": "https://bandcamp.com/search?item_type=t&q=",
    },
}

# "(Official Video)", "[4K]", "(Letra)": atrapalham a busca nas lojas. Só sai o trecho entre
# parênteses ou colchetes que traga uma destas palavras inteiras.
_RUIDO = re.compile(
    r"[(\[][^)\]]*\b(?:official|oficial|video|vídeo|clipe|clip|audio|áudio|lyrics?|letra|legendado|visualizer|hd|hq|4k)\b[^)\]]*[)\]]",
    re.I,
)


def alternativas(info: dict) -> list[Grupo]:
    busca = _termo_de_busca(info)
    # No Internet Archive, sinais como - ! : e as palavras AND, OR e NOT em maiúsculas são comandos.
    enderecos = {_ARCHIVE: re.sub(r"[^\w\s]", " ", busca).lower()}
    return [
        Grupo(grupo, [Fonte(nome, url + quote_plus(enderecos.get(url, busca))) for nome, url in fontes.items()])
        for grupo, fontes in _GRUPOS.items()
    ]


def _termo_de_busca(info: dict) -> str:
    titulo = info.get("title") or ""
    if info.get("track") and info.get("artists"):
        return f"{info['artists'][0]} {info['track']}"
    # "Música | Nome do evento | Canal": com o título inteiro, a loja não acha nada.
    return " ".join(_RUIDO.sub(" ", titulo).split(" | ")[0].split()) or titulo
