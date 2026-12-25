"""Do link ao arquivo: confere a licença, baixa, dá nome e registra.

A licença é conferida aqui, com dados lidos no momento do download. O que a página ou a
linha de comando já sabiam sobre o vídeo não libera nada.
"""

from __future__ import annotations

import contextlib
import itertools
import re
import secrets
import shutil
import time
import unicodedata
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from . import links, youtube
from .alternativas import Grupo, alternativas
from .arquivos import substituir
from .autorizacoes import CANAL, Autorizacoes
from .erros import ErroParaUsuario
from .licenca import BLOQUEADO, CONFERIR, Decisao, avaliar
from .registro import Entrada, Registro

FORMATOS = tuple(youtube.FORMATOS)


class PedeConferencia(ErroParaUsuario):
    """A licença tem uma ressalva que uma pessoa precisa olhar antes de baixar."""


@dataclass(frozen=True)
class Ficha:
    id: str
    url: str
    titulo: str
    canal: str
    duracao: float | None
    decisao: Decisao
    alternativas: list[Grupo]
    na_pasta: dict[str, Resultado]
    """O que já foi baixado deste vídeo e continua na pasta, por formato."""


@dataclass(frozen=True)
class Resultado:
    arquivo: str
    credito: str
    ja_existia: bool = False
    avisos: list[str] = field(default_factory=list)


class Motor:
    def __init__(self, pasta: Path):
        self.pasta = pasta
        self.autorizacoes = Autorizacoes(pasta / "autorizacoes.json")
        self.registro = Registro(pasta)

    def problemas(self) -> list[str]:
        return youtube.problemas()

    def playlist(self, id_playlist: str) -> youtube.Playlist:
        return youtube.ler_playlist(id_playlist)

    def verificar(self, id_video: str) -> Ficha:
        return self._ficha(youtube.ler(id_video))

    def autorizar(self, id_video: str, tipo: str, fundamento: str, comprovante: str, **anos: int | None) -> Ficha:
        info = youtube.ler(id_video)
        campo_id, campo_nome = ("channel_id", "channel") if tipo == CANAL else ("id", "title")
        alvo = info.get(campo_id) or ""
        self.autorizacoes.registrar(tipo, alvo, info.get(campo_nome) or alvo, fundamento, comprovante, **anos)
        return self._ficha(info)

    def baixar(self, id_video: str, formato: str, conferido: bool, progredir: youtube.Progresso) -> Resultado:
        if formato not in FORMATOS:
            raise ErroParaUsuario(f"Formato desconhecido. Use um destes: {', '.join(FORMATOS)}.")
        try:
            return self._baixar(id_video, formato, conferido, progredir)
        except OSError as erro:  # unidade desligada, disco cheio, pasta sem permissão
            raise ErroParaUsuario(f"Não consegui usar a pasta {self.pasta}: {erro}") from erro

    def _baixar(self, id_video: str, formato: str, conferido: bool, progredir: youtube.Progresso) -> Resultado:
        if anterior := self._na_pasta(id_video).get(formato):
            return anterior
        if not youtube.ffmpeg():
            raise ErroParaUsuario(self.problemas()[0])

        info: dict = {}
        decisao: Decisao | None = None

        def liberar(lido: dict) -> str:
            nonlocal info, decisao
            info, decisao = dict(lido), self._decidir(lido)  # cópia: o yt-dlp esvazia o original no fim
            if decisao.situacao == BLOQUEADO:
                raise ErroParaUsuario(decisao.motivo)
            if decisao.situacao == CONFERIR and not conferido:
                raise PedeConferencia(f"Confira o vídeo antes de baixar. {' '.join(decisao.alertas) or decisao.motivo}")
            return _credito(lido, decisao, formato)

        with self._pasta_de_trabalho() as trabalho:
            baixado = youtube.baixar(id_video, formato, trabalho, liberar, progredir)
            arquivo = _mover_sem_sobrescrever(baixado, self.pasta / _nome_de_arquivo(info.get("title") or "", id_video, formato))

        credito = _credito(info, decisao, formato)
        canal_url = f"https://www.youtube.com/channel/{info['channel_id']}" if info.get("channel_id") else ""
        entrada = Entrada(
            baixado_em=datetime.now().astimezone().isoformat(timespec="seconds"),
            id=id_video,
            titulo=info.get("title") or id_video,
            canal=info.get("channel") or "",
            canal_url=canal_url,
            url=links.url_do_video(id_video),
            licenca=decisao.licenca.nome,
            licenca_url=decisao.licenca.url,
            motivo=decisao.motivo,
            alertas=list(decisao.alertas),
            conferido=decisao.situacao == CONFERIR,
            credito=credito,
            arquivo=arquivo.name,
            licenca_no_youtube=info.get("license") or "",
            publicado_em=info.get("upload_date") or "",
            descricao=info.get("description") or "",
        )
        try:
            csv_em_dia = self.registro.anotar(entrada)
        except OSError:
            arquivo.unlink(missing_ok=True)  # música fora do registro ficaria sem a prova da licença
            raise
        avisos = [] if csv_em_dia else ["O registro.csv não foi atualizado, talvez por estar aberto em outro programa. Ele é refeito no próximo download."]
        return Resultado(arquivo.name, credito, avisos=avisos)

    def _decidir(self, info: dict) -> Decisao:
        return avaliar(info, self.autorizacoes.para(info["id"], info.get("channel_id")))

    def _ficha(self, info: dict) -> Ficha:
        decisao = self._decidir(info)
        return Ficha(
            id=info["id"],
            url=links.url_do_video(info["id"]),
            titulo=info.get("title") or info["id"],
            canal=info.get("channel") or "",
            duracao=info.get("duration"),
            decisao=decisao,
            alternativas=alternativas(info) if decisao.situacao == BLOQUEADO else [],
            na_pasta=self._na_pasta(info["id"]),
        )

    def _na_pasta(self, id_video: str) -> dict[str, Resultado]:
        return {
            Path(entrada.arquivo).suffix[1:]: Resultado(entrada.arquivo, entrada.credito, ja_existia=True)
            for entrada in reversed(self.registro.listar())  # a mais nova por último: é ela que fica
            if entrada.id == id_video and (self.pasta / entrada.arquivo).is_file()
        }

    @contextlib.contextmanager
    def _pasta_de_trabalho(self) -> Iterator[Path]:
        """Pasta ao lado das músicas, no mesmo disco. Só o arquivo pronto sai dela."""
        self.pasta.mkdir(parents=True, exist_ok=True)
        for resto in self.pasta.glob(".baixando-*"):  # sobra de quando a janela foi fechada no meio
            with contextlib.suppress(OSError):  # a linha de comando pode ter acabado de apagar a dela
                if time.time() - resto.stat().st_mtime > 24 * 3600:
                    shutil.rmtree(resto, ignore_errors=True)
        # mkdir comum: a pasta do tempfile só abre para quem criou, e no Windows a música sairia dela trancada.
        trabalho = self.pasta / f".baixando-{secrets.token_hex(8)}"
        trabalho.mkdir()
        try:
            yield trabalho
        finally:
            shutil.rmtree(trabalho, ignore_errors=True)


def _credito(info: dict, decisao: Decisao, formato: str) -> str:
    """Os itens que a CC BY pede: título, autor, link, licença com link e o que foi alterado."""
    licenca = decisao.licenca
    # Vídeo assinado por vários canais: `creators` traz todos e `channel`, só o primeiro. Quando o canal não
    # está na lista, ela é o artista de uma gravação que toca no vídeo, e não quem deu a licença.
    canal, autores = info.get("channel") or "autor não informado", info.get("creators") or []
    autor = ", ".join(autores) if canal in autores else canal
    partes = [
        f"“{info.get('title') or info['id']}”, de {autor}",
        f"Fonte: {links.url_do_video(info['id'])}",
        f"Licença: {licenca.nome} ({licenca.url})" if licenca.url else licenca.nome,
        f"Alterações: áudio extraído do vídeo e salvo em {formato.upper()}",
    ]
    return ". ".join(partes) + "."


def _nome_de_arquivo(titulo: str, id_video: str, formato: str) -> str:
    """Nome aceito no Windows. O ID no fim distingue músicas de mesmo título e leva de volta ao vídeo."""
    # Categorias C*, Zl e Zp: caracteres de controle, que incluem os que invertem a leitura do nome.
    limpo = "".join(" " if c in '<>:"/\\|?*' or unicodedata.category(c)[0] == "C" or unicodedata.category(c) in ("Zl", "Zp") else c for c in titulo)
    # Corta em bytes: em japonês ou com emoji, 120 letras passam do limite de nome do Linux e do macOS.
    limpo = " ".join(limpo.split()).encode()[:120].decode(errors="ignore").strip(" .")
    # No Windows 10, "Aux.qualquer coisa" é uma porta do computador, não um arquivo.
    limpo = re.sub(r"(?i)^(con|prn|aux|nul|com\d|lpt\d) ?\.", r"\1_", limpo)
    return f"{limpo} [{id_video}].{formato}".lstrip()


def _mover_sem_sobrescrever(origem: Path, destino: Path) -> Path:
    for numero in itertools.count(1):
        alvo = destino if numero == 1 else destino.with_name(f"{destino.stem} ({numero}){destino.suffix}")
        try:
            alvo.open("xb").close()  # reserva o nome; falha se já houver um arquivo
        except FileExistsError:
            continue
        try:
            substituir(origem, alvo)
        except OSError:
            alvo.unlink(missing_ok=True)
            raise
        return alvo
