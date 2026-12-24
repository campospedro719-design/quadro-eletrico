"""Do link ao arquivo: confere a licença, baixa, dá nome e registra.

A licença é conferida aqui, com dados lidos no momento do download. O que a página ou a
linha de comando já sabiam sobre o vídeo não libera nada.
"""

from __future__ import annotations

import contextlib
import itertools
import shutil
import tempfile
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


@dataclass(frozen=True)
class Ficha:
    id: str
    url: str
    titulo: str
    canal: str
    duracao: float | None
    decisao: Decisao
    alternativas: list[Grupo]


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
        if anterior := self._ja_baixada(id_video, formato):
            return Resultado(anterior.arquivo, anterior.credito, ja_existia=True)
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
                raise ErroParaUsuario(f"Confira o vídeo antes de baixar. {' '.join(decisao.alertas) or decisao.motivo}")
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
        avisos = []
        if not self.registro.anotar(entrada):
            avisos.append("O registro.csv está aberto em outro programa e será atualizado no próximo download.")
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
        )

    def _ja_baixada(self, id_video: str, formato: str) -> Entrada | None:
        for entrada in self.registro.listar():
            if entrada.id == id_video and entrada.arquivo.endswith(f".{formato}") and (self.pasta / entrada.arquivo).is_file():
                return entrada
        return None

    @contextlib.contextmanager
    def _pasta_de_trabalho(self) -> Iterator[Path]:
        """Pasta ao lado das músicas, no mesmo disco. Só o arquivo pronto sai dela."""
        self.pasta.mkdir(parents=True, exist_ok=True)
        for resto in self.pasta.glob(".baixando-*"):  # sobra de quando a janela foi fechada no meio
            if time.time() - resto.stat().st_mtime > 24 * 3600:
                shutil.rmtree(resto, ignore_errors=True)
        with tempfile.TemporaryDirectory(prefix=".baixando-", dir=self.pasta, ignore_cleanup_errors=True) as trabalho:
            yield Path(trabalho)


def _credito(info: dict, decisao: Decisao, formato: str) -> str:
    """Os itens que a CC BY pede: título, autor, link, licença com link e o que foi alterado."""
    licenca = decisao.licenca
    partes = [
        f"“{info.get('title') or info['id']}”, de {info.get('channel') or 'autor não informado'}",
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
