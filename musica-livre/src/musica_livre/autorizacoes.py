"""Exceções que o usuário assume: vídeo ou canal liberado por um motivo que o YouTube não mostra.

Serve para conteúdo próprio, autorização por escrito, licença livre publicada fora do
YouTube e domínio público. Cada exceção exige um comprovante e fica gravada em arquivo.
"""

from __future__ import annotations

import json
import os
import threading
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from .erros import ErroParaUsuario

VIDEO = "video"
CANAL = "canal"

FUNDAMENTOS = {
    "proprio": "Conteúdo próprio",
    "autorizacao": "Autorização do titular",
    "licenca-livre": "Licença livre publicada fora do YouTube",
    "dominio-publico": "Domínio público",
}

COMPROVANTE_MINIMO = 10


class AutorizacaoInvalida(ErroParaUsuario):
    """Faltou dado para registrar a exceção."""


class ArquivoIlegivel(ErroParaUsuario):
    """O arquivo de autorizações existe, mas não pôde ser entendido."""


@dataclass(frozen=True)
class Autorizacao:
    tipo: str
    id: str
    nome: str
    fundamento: str
    comprovante: str
    registrada_em: str

    @property
    def descricao(self) -> str:
        alvo = "este vídeo" if self.tipo == VIDEO else f"o canal {self.nome}"
        return f"{FUNDAMENTOS[self.fundamento]} para {alvo}: {self.comprovante}"


class Autorizacoes:
    """Lê o arquivo a cada consulta: o que a linha de comando grava vale na página já aberta."""

    def __init__(self, arquivo: Path):
        self.arquivo = arquivo
        self._trava = threading.Lock()

    def listar(self) -> list[Autorizacao]:
        try:
            dados = json.loads(self.arquivo.read_text(encoding="utf-8"))
            lista = [Autorizacao(**item) for item in dados]
            if any(a.tipo not in (VIDEO, CANAL) or a.fundamento not in FUNDAMENTOS or not a.id for a in lista):
                raise ValueError("tipo, fundamento ou id fora do esperado")
        except FileNotFoundError:
            return []
        except (ValueError, TypeError) as erro:
            # Tratar como vazio faria o próximo registro apagar o histórico de autorizações.
            raise ArquivoIlegivel(f"Não consegui ler {self.arquivo}: {erro}. Corrija ou renomeie o arquivo.") from erro
        return lista

    def para(self, id_video: str | None, id_canal: str | None) -> Autorizacao | None:
        """A autorização do vídeo tem prioridade sobre a do canal, por ser mais específica."""
        lista = self.listar()
        for tipo, codigo in ((VIDEO, id_video), (CANAL, id_canal)):
            for autorizacao in lista:
                if codigo and autorizacao.tipo == tipo and autorizacao.id == codigo:
                    return autorizacao
        return None

    def registrar(self, tipo: str, id: str, nome: str, fundamento: str, comprovante: str) -> Autorizacao:
        comprovante = " ".join(comprovante.split())
        if tipo not in (VIDEO, CANAL):
            raise AutorizacaoInvalida("Escolha entre autorizar o vídeo ou o canal.")
        if not id:
            raise AutorizacaoInvalida("O YouTube não informou o código do canal. Autorize só o vídeo.")
        if fundamento not in FUNDAMENTOS:
            raise AutorizacaoInvalida(f"Fundamento desconhecido. Use um destes: {', '.join(FUNDAMENTOS)}.")
        if len(comprovante) < COMPROVANTE_MINIMO:
            raise AutorizacaoInvalida("Descreva o comprovante: link da licença, e-mail do titular com a data, número do contrato.")

        nova = Autorizacao(tipo, id, nome, fundamento, comprovante, datetime.now().astimezone().isoformat(timespec="seconds"))
        with self._trava:
            self._gravar([a for a in self.listar() if (a.tipo, a.id) != (tipo, id)] + [nova])
        return nova

    def remover(self, tipo: str, id: str) -> bool:
        with self._trava:
            antes = self.listar()
            depois = [a for a in antes if (a.tipo, a.id) != (tipo, id)]
            if len(depois) == len(antes):
                return False
            self._gravar(depois)
        return True

    def _gravar(self, lista: list[Autorizacao]) -> None:
        self.arquivo.parent.mkdir(parents=True, exist_ok=True)
        provisorio = self.arquivo.with_suffix(".tmp")
        provisorio.write_text(json.dumps([asdict(a) for a in lista], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(provisorio, self.arquivo)
