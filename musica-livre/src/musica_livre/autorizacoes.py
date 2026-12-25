"""Exceções que o usuário assume: vídeo ou canal liberado por um motivo que o YouTube não mostra.

Serve para conteúdo próprio, autorização por escrito, licença livre publicada pelo autor
e domínio público. Cada exceção exige um comprovante e fica gravada em arquivo.
"""

from __future__ import annotations

import json
import os
import re
import threading
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from .arquivos import substituir
from .erros import ErroParaUsuario

VIDEO = "video"
CANAL = "canal"

FUNDAMENTOS = {
    "proprio": "Conteúdo próprio",
    "autorizacao": "Autorização do titular",
    "licenca-livre": "Licença livre publicada pelo autor",
    "dominio-publico": "Domínio público",
}

COMPROVANTE_MINIMO = 10
_LINK = re.compile(r"https?://(?:\([^\s()]*\)|[^\s()])+")

# Lei 9.610/98, arts. 41 e 96: 70 anos contados de 1º de janeiro do ano seguinte ao da morte ou da gravação.
_PRAZO_DO_DOMINIO_PUBLICO = 71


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

    def registrar(
        self,
        tipo: str,
        id: str,
        nome: str,
        fundamento: str,
        comprovante: str,
        morte_do_autor: int | None = None,
        ano_da_gravacao: int | None = None,
    ) -> Autorizacao:
        """Os dois anos só são usados, e exigidos, quando o fundamento é domínio público."""
        comprovante = " ".join(comprovante.split())
        if tipo not in (VIDEO, CANAL):
            raise AutorizacaoInvalida("Escolha entre autorizar o vídeo ou o canal.")
        if not id:
            raise AutorizacaoInvalida("O YouTube não informou o código do canal. Autorize só o vídeo.")
        if fundamento not in FUNDAMENTOS:
            raise AutorizacaoInvalida(f"Fundamento desconhecido. Use um destes: {', '.join(FUNDAMENTOS)}.")
        if len(comprovante) < COMPROVANTE_MINIMO:
            raise AutorizacaoInvalida("Descreva o comprovante: link da licença, e-mail do titular com a data, número do contrato.")
        if fundamento == "licenca-livre" and not link_em(comprovante):
            raise AutorizacaoInvalida("Cole no comprovante o link da página em que o autor publicou a licença. Se foi na descrição, o link do vídeo.")
        if fundamento == "dominio-publico":
            if tipo == CANAL:
                raise AutorizacaoInvalida("Domínio público vale música por música. Autorize só este vídeo.")
            _conferir_prazos(morte_do_autor, ano_da_gravacao)
            comprovante = f"último autor morto, ou obra anônima publicada, em {morte_do_autor}; gravação de {ano_da_gravacao}. {comprovante}"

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
        provisorio = self.arquivo.with_suffix(f".{os.getpid()}.tmp")  # a página e a linha de comando podem gravar juntas
        provisorio.write_text(json.dumps([asdict(a) for a in lista], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        substituir(provisorio, self.arquivo)


def link_em(texto: str) -> str:
    """O primeiro endereço do texto, sem a pontuação da frase em volta. Vazio se não houver."""
    achado = _LINK.search(texto)
    return achado[0].rstrip(".,;:!?>]}\"'”’") if achado else ""


def _conferir_prazos(morte_do_autor: int | None, ano_da_gravacao: int | None) -> None:
    # Lei 9.610/98, art. 43: obra anônima conta da primeira publicação, com o mesmo prazo.
    if not morte_do_autor or not ano_da_gravacao:
        raise AutorizacaoInvalida(
            "Informe o ano da gravação e o ano em que morreu o último autor. Se o autor é desconhecido, o ano em que a obra foi publicada."
        )
    if min(morte_do_autor, ano_da_gravacao) < 1000:
        raise AutorizacaoInvalida("Escreva o ano com quatro algarismos.")
    limite = datetime.now().year - _PRAZO_DO_DOMINIO_PUBLICO
    if morte_do_autor > limite:
        raise AutorizacaoInvalida(
            f"A composição ainda é protegida no Brasil: o último autor precisa ter morrido até {limite}, ou a obra anônima ter sido publicada até lá."
        )
    if ano_da_gravacao > limite:
        raise AutorizacaoInvalida(
            f"A gravação ainda é protegida no Brasil: só as feitas até {limite} estão em domínio público, mesmo que a composição seja antiga."
        )
