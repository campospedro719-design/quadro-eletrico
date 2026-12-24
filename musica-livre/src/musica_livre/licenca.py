"""Decide se uma música pode ser baixada, só com os dados que o YouTube mostra.

Sem prova de licença livre, não baixa. A marcação Creative Commons é feita por quem
publicou e o YouTube não confere a titularidade, então ela libera sozinha só quando nada
no vídeo a contradiz. Havendo contradição, uma pessoa precisa olhar e assumir.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from .autorizacoes import FUNDAMENTOS, Autorizacao

LIBERADO = "liberado"
CONFERIR = "conferir"
BLOQUEADO = "bloqueado"


@dataclass(frozen=True)
class Licenca:
    nome: str
    url: str
    uso: str
    """O que a licença permite, em uma frase."""


@dataclass(frozen=True)
class Decisao:
    situacao: str
    motivo: str
    licenca: Licenca | None = None
    alertas: tuple[str, ...] = ()


def licenca_cc(codigo: str, versao: str) -> Licenca:
    """`codigo` como nos endereços da Creative Commons: by, by-sa, by-nc-nd, zero, mark."""
    codigo = codigo.lower()
    if codigo in ("zero", "mark"):
        nome = "CC0 1.0" if codigo == "zero" else "Domínio público"
        return Licenca(
            nome,
            f"https://creativecommons.org/publicdomain/{codigo}/1.0/deed.pt-br",
            "Uso livre, inclusive comercial. Citar o autor é cortesia.",
        )
    partes = codigo.split("-")
    uso = "Pode usar sem alterar" if "nd" in partes else "Pode usar e editar"
    uso += ", mas não comercialmente" if "nc" in partes else ", inclusive comercialmente"
    uso += ", citando o crédito"
    if "sa" in partes:
        uso += " e publicando sob a mesma licença o que criar a partir dela"
    return Licenca(f"CC {codigo.upper()} {versao}", f"https://creativecommons.org/licenses/{codigo}/{versao}/deed.pt-br", uso + ".")


# A opção "Creative Commons" do YouTube é sempre CC BY.
CC_BY_DO_YOUTUBE = licenca_cc("by", "3.0")


def avaliar(info: dict, autorizacao: Autorizacao | None = None) -> Decisao:
    """Recebe os dados do vídeo como o yt-dlp devolve e a exceção registrada, se houver."""
    if info.get("live_status") in ("is_live", "is_upcoming", "post_live"):
        return Decisao(BLOQUEADO, "É uma transmissão ao vivo. Tente depois que ela terminar e virar vídeo.")

    if autorizacao:
        return Decisao(LIBERADO, autorizacao.descricao, Licenca(FUNDAMENTOS[autorizacao.fundamento], "", ""))

    alertas = _contradicoes(info)
    citadas = licencas_citadas(info.get("description") or "")

    if "creative commons" in (info.get("license") or "").lower():
        restritivas = [c for c in citadas if c.nome.startswith(("CC BY-NC", "CC BY-ND", "CC BY-SA"))]
        if restritivas:
            alertas.append(f"A descrição cita {restritivas[0].nome}, mais restritiva que a marcação do YouTube (CC BY). Vale a mais restritiva.")
        return Decisao(
            CONFERIR if alertas else LIBERADO,
            "O canal marcou o vídeo como Creative Commons.",
            restritivas[0] if restritivas else CC_BY_DO_YOUTUBE,
            tuple(alertas),
        )

    if citadas:
        if len(citadas) > 1:
            alertas.append(f"A descrição cita mais de uma licença: {', '.join(c.nome for c in citadas)}. Veja qual é a da música.")
        return Decisao(
            CONFERIR,
            f"No YouTube a licença é a padrão, mas a descrição cita {citadas[0].nome}. Veja se a citação é sobre esta música ou só sobre uma trilha de fundo.",
            citadas[0],
            tuple(alertas),
        )

    return Decisao(BLOQUEADO, "Licença padrão do YouTube: o autor não liberou cópia.")


# ---------------------------------------------------------------- licença citada na descrição

_LINK_CC = re.compile(r"creativecommons\.org/licenses/(by(?:-nc)?(?:-nd|-sa)?)/(\d\.\d)", re.I)
_LINK_DOMINIO_PUBLICO = re.compile(r"creativecommons\.org/publicdomain/(zero|mark)/1\.0", re.I)
_SIGLA_CC = re.compile(r"\bCC[ -]BY((?:[ -]NC)?(?:[ -](?:ND|SA))?)[ -]?v?(\d\.\d)\b", re.I)
_SIGLA_CC0 = re.compile(r"\bCC[ -]?0\b", re.I)


def licencas_citadas(texto: str) -> list[Licenca]:
    """Licenças livres citadas em um texto, sem repetição, na ordem: links, depois siglas."""
    achadas = [licenca_cc(codigo, versao) for codigo, versao in _LINK_CC.findall(texto)]
    achadas += [licenca_cc(codigo, "1.0") for codigo in _LINK_DOMINIO_PUBLICO.findall(texto)]
    achadas += [licenca_cc("by" + extra.replace(" ", "-"), versao) for extra, versao in _SIGLA_CC.findall(texto)]
    if _SIGLA_CC0.search(texto):
        achadas.append(licenca_cc("zero", "1.0"))
    return list(dict.fromkeys(achadas))


# ------------------------------------------------------------------ sinais de contradição

_SINAIS_NA_DESCRICAO = (
    (r"provided to youtube by", "A descrição foi gerada por uma distribuidora (“Provided to YouTube by”): é lançamento comercial."),
    (r"all rights reserved|todos os direitos reservados", "A descrição diz “todos os direitos reservados”, o contrário de licença livre."),
    (
        r"no copyright infringement|(?:do not|don'?t) own (?:the |any )?(?:rights|copyright|music|song|audio)|nao (?:possuo|tenho|detenho) (?:os )?direitos",
        "Quem publicou declara não ser dono da música.",
    ),
    (r"\bfair use\b", "A descrição alega “fair use”, argumento de quem usa obra de terceiros."),
)
_SINAIS_NO_TITULO = (
    (r"\bcover\b", "O título diz “cover”: a composição costuma ser de outra pessoa, e a licença do canal não a cobre."),
    (r"\b(?:remix|mashup|bootleg)\b", "O título indica remix: a gravação original pode ser de outra pessoa."),
    (r"\bkaraoke\b", "O título diz “karaokê”: a composição costuma ser de outra pessoa."),
)


def _contradicoes(info: dict) -> list[str]:
    descricao = _sem_acento(info.get("description") or "")
    titulo = _sem_acento(info.get("title") or "")
    alertas = []

    if info.get("track") or info.get("album"):
        faixa = info.get("track") or info.get("album")
        artista = info.get("artist") or ", ".join(info.get("artists") or []) or "artista não informado"
        alertas.append(f"O YouTube reconheceu no vídeo a gravação “{faixa}”, de {artista}. A licença só vale se o canal for o titular dela.")

    alertas += [aviso for padrao, aviso in _SINAIS_NA_DESCRICAO if re.search(padrao, descricao)]
    alertas += [aviso for padrao, aviso in _SINAIS_NO_TITULO if re.search(padrao, titulo)]
    return alertas


def _sem_acento(texto: str) -> str:
    decomposto = unicodedata.normalize("NFD", texto.lower())
    return "".join(letra for letra in decomposto if not unicodedata.combining(letra))
