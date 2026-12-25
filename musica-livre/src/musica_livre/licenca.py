"""Decide se uma música pode ser baixada, só com os dados que o YouTube mostra.

Sem prova de licença livre, não baixa. A marcação Creative Commons é feita por quem
publicou e o YouTube não confere a titularidade, então ela libera sozinha só quando nada
no vídeo a contradiz. Havendo contradição, uma pessoa precisa olhar e assumir.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace

from .autorizacoes import FUNDAMENTOS, VIDEO, Autorizacao, link_em
from .descricao import frases, ressalva, simplificar, sinais_de_outro_dono, so_fala_da_imagem
from .erros import ErroParaUsuario

LIBERADO = "liberado"
CONFERIR = "conferir"
BLOQUEADO = "bloqueado"

# Textos inteiros da linha "License" da página do vídeo, que o yt-dlp lê em inglês.
# Procurar "creative commons" no meio do texto liberaria até uma frase que dissesse o contrário.
_CREATIVE_COMMONS = {
    "creative commons attribution license (reuse allowed)",
    "creative commons attribution licence (reuse allowed)",
}
_PADRAO = {"", "standard youtube license", "standard youtube licence"}

# O YouTube não mostra a versão da licença. Segundo a Wikimedia Commons, passou de 3.0 para 4.0 nesta data.
_INICIO_DA_VERSAO_4 = "20250801"


class LicencaNaoLida(ErroParaUsuario):
    """A página veio sem o trecho em que a licença aparece. Não é o mesmo que licença padrão."""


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
            "Uso livre, inclusive comercial. Cite o autor: no Brasil, ter o nome indicado é direito dele.",
        )
    partes = codigo.split("-")
    uso = "Pode usar sem alterar" if "nd" in partes else "Pode usar e editar"
    uso += ", mas não comercialmente" if "nc" in partes else ", inclusive comercialmente"
    uso += ", citando o crédito"
    if "sa" in partes:
        uso += " e publicando sob a mesma licença o que criar a partir dela"
    return Licenca(f"CC {codigo.upper()} {versao}", f"https://creativecommons.org/licenses/{codigo}/{versao}/deed.pt-br", uso + ".")


def _marcacao_do_youtube(info: dict) -> Licenca:
    """A opção "Creative Commons" do YouTube é sempre CC BY. A versão é a que o autor escreveu ou, sem isso, a da época do vídeo."""
    da_musica = "\n".join(frase for frase in frases(info.get("description") or "") if not so_fala_da_imagem(frase))
    escritas = [citada for citada in licencas_citadas(da_musica) if citada.nome.startswith("CC BY ")]
    if len(escritas) == 1:
        return escritas[0]
    return licenca_cc("by", "4.0" if (info.get("upload_date") or "") >= _INICIO_DA_VERSAO_4 else "3.0")


def _licenca_da_autorizacao(autorizacao: Autorizacao, info: dict) -> Licenca:
    if autorizacao.fundamento != "licenca-livre":
        return Licenca(FUNDAMENTOS[autorizacao.fundamento], "", "")
    if citadas := licencas_citadas(autorizacao.comprovante):
        return citadas[0]
    if info.get("id") and info["id"] in autorizacao.comprovante:  # o comprovante é a descrição deste vídeo
        citadas = licencas_citadas(info.get("description") or "")
        if len(citadas) == 1:
            return citadas[0]
    return Licenca("Licença livre do autor", link_em(autorizacao.comprovante), "")


def avaliar(info: dict, autorizacao: Autorizacao | None = None) -> Decisao:
    """Recebe os dados do vídeo como o yt-dlp devolve e a exceção registrada, se houver."""
    if info.get("live_status") not in (None, "not_live", "was_live"):
        return Decisao(BLOQUEADO, "É uma transmissão ao vivo ou estreia. Tente depois que ela terminar e virar vídeo.")

    descricao = info.get("description") or ""
    alertas = _contradicoes(info)
    if autorizacao:
        if autorizacao.tipo == VIDEO:  # quem autoriza um vídeo olhou aquele vídeo
            alertas.clear()
        elif autorizacao.fundamento == "licenca-livre" and (trecho := ressalva(descricao)):
            alertas.append(f"A descrição deste vídeo restringe o uso: “{trecho}”. Veja se a licença que você registrou para o canal vale para ele.")
        return Decisao(CONFERIR if alertas else LIBERADO, autorizacao.descricao, _licenca_da_autorizacao(autorizacao, info), tuple(alertas))

    marcacao = (info.get("license") or "").strip()
    if not marcacao and not info.get("channel"):
        # O yt-dlp tira o nome do canal e a licença do mesmo trecho da página: sem um, o outro não foi lido.
        raise LicencaNaoLida("O YouTube não informou a licença deste vídeo. Tente de novo em alguns minutos.")
    citadas = licencas_citadas(descricao)

    if marcacao.casefold() in _CREATIVE_COMMONS:
        licenca = _marcacao_do_youtube(info)
        restritivas = [c for c in citadas if c.nome.startswith(("CC BY-NC", "CC BY-ND", "CC BY-SA"))]
        if restritivas:
            licenca = min(restritivas, key=lambda c: ("-NC" not in c.nome, "-ND" not in c.nome))
            alertas.append(f"A descrição cita {licenca.nome}, mais restritiva que a marcação do YouTube (CC BY). Vale a mais restritiva.")
        elif trecho := ressalva(descricao):
            licenca = replace(licenca, nome=f"{licenca.nome}, com a restrição escrita na descrição do vídeo", uso="Veja na descrição o que o autor não permite.")
            alertas.append(f"A descrição restringe o uso mais que a marcação do YouTube (CC BY): “{trecho}”. Vale a descrição.")
        return Decisao(CONFERIR if alertas else LIBERADO, "O canal marcou o vídeo como Creative Commons.", licenca, tuple(alertas))

    if marcacao.casefold() not in _PADRAO:
        return Decisao(BLOQUEADO, f"O YouTube mostra uma licença que este programa não reconhece: “{marcacao}”.")

    if citadas or _FALA_EM_CC.search(simplificar(descricao)):
        # Pode ser a licença da foto da capa, ou uma frase como "isto não é CC0". Quem leu a descrição registra e assume.
        nomes = ", ".join(c.nome for c in citadas) or "Creative Commons"
        return Decisao(BLOQUEADO, f"Licença padrão do YouTube. A descrição cita {nomes}: se for a licença desta música, registre uma autorização.")
    return Decisao(BLOQUEADO, "Licença padrão do YouTube: o autor não liberou cópia.")


# ---------------------------------------------------------------- licença citada na descrição

# Procuradas no texto simplificado: minúsculas, sem acento, com hífen comum.
_LINK_CC = re.compile(r"creativecommons\.org/licenses/(by(?:-nc)?(?:-nd|-sa)?)/(\d\.\d)")
_LINK_DOMINIO_PUBLICO = re.compile(r"creativecommons\.org/publicdomain/(zero|mark)/1\.0")
_SIGLA_CC = re.compile(r"\b(?:cc|creative commons)[ _-]by((?:[ _/-]{1,3}nc)?(?:[ _/-]{1,3}(?:nd|sa))?)[ _-]?\(?v?(\d\.\d)\b")
_SIGLA_CC0 = re.compile(r"\bcc[ -]?0\b")
_FALA_EM_CC = re.compile(r"\bcreative ?commons\b|\bcc[ -]?by\b")

# O nome oficial, que o site da Creative Commons manda copiar: "Attribution-NonCommercial-ShareAlike 4.0 International".
_ELEMENTOS = {
    "nc": r"(?:uso )?n(?:on|ao|o)[ -]?com+ercial",
    "nd": r"no[ -]?deriv\w*(?: works)?|se[mn][ -]?deriv\w*|sin[ -]?(?:obra)?[ -]?deriv\w*",
    "sa": r"share[ -]?alike|compart\w*(?:[ -]igual| pela mesma licenca)?",
}
_POR_EXTENSO = re.compile(
    rf"\b(?:attribution|atribuicao|atribucion|reconocimiento)((?:[ ,-]+(?:{'|'.join(_ELEMENTOS.values())}))*)[ -]+\(?v?(\d\.\d)\b"
)


def licencas_citadas(texto: str) -> list[Licenca]:
    """Licenças livres citadas em um texto, sem repetição, na ordem: links, siglas, nomes por extenso."""
    texto = simplificar(" ".join(texto.split()))
    achadas = [licenca_cc(codigo, versao) for codigo, versao in _LINK_CC.findall(texto)]
    achadas += [licenca_cc(codigo, "1.0") for codigo in _LINK_DOMINIO_PUBLICO.findall(texto)]
    achadas += [licenca_cc("-".join(["by", *re.findall("nc|nd|sa", extra)]), versao) for extra, versao in _SIGLA_CC.findall(texto)]
    for extra, versao in _POR_EXTENSO.findall(texto):
        achadas.append(licenca_cc("-".join(["by", *(sigla for sigla, nome in _ELEMENTOS.items() if re.search(nome, extra))]), versao))
    if _SIGLA_CC0.search(texto):
        achadas.append(licenca_cc("zero", "1.0"))
    return list(dict.fromkeys(achadas))


# ------------------------------------------------------------------ sinais de contradição

_SINAIS_NO_TITULO = (
    (r"\bcover\b", "O título diz “cover”: a composição costuma ser de outra pessoa, e a licença do canal não a cobre."),
    (r"\b(?:remix|mashup|bootleg)\b", "O título indica remix: a gravação original pode ser de outra pessoa."),
    (r"\bkaraoke\b", "O título diz “karaokê”: a composição costuma ser de outra pessoa."),
)


def _contradicoes(info: dict) -> list[str]:
    alertas = []
    if info.get("track") or info.get("album"):
        faixa = info.get("track") or info.get("album")
        artista = info.get("artist") or ", ".join(info.get("artists") or []) or "artista não informado"
        alertas.append(f"A ficha do vídeo identifica a gravação “{faixa}”, de {artista}. A licença só vale se o canal for o titular dela.")

    titulo = simplificar(info.get("title") or "")
    alertas += sinais_de_outro_dono(info.get("description") or "")
    alertas += [aviso for padrao, aviso in _SINAIS_NO_TITULO if re.search(padrao, titulo)]
    return alertas
