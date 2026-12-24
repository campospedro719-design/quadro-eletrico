"""Registro do que foi baixado, com a licença vista no dia.

O canal pode mudar a marcação do vídeo depois. Este registro guarda o que o YouTube
mostrava na data do download, que é o comprovante de quem usa a música.

`registro.jsonl` é a fonte: só recebe linhas novas. `registro.csv` é uma cópia para abrir
no Excel, refeita a cada download; se estiver aberto no Excel, fica para o próximo.
"""

from __future__ import annotations

import csv
import json
import os
import threading
from dataclasses import asdict, dataclass, fields
from pathlib import Path

from .arquivos import substituir

_COLUNAS = {
    "baixado_em": "Baixado em",
    "titulo": "Título",
    "canal": "Canal",
    "url": "Link",
    "licenca": "Licença",
    "licenca_url": "Texto da licença",
    "licenca_no_youtube": "Licença como o YouTube mostrou",
    "motivo": "Por que foi liberado",
    "alertas": "Alertas",
    "conferido": "Conferido por você",
    "credito": "Crédito para citar",
    "arquivo": "Arquivo",
}


@dataclass(frozen=True)
class Entrada:
    baixado_em: str
    id: str
    titulo: str
    canal: str
    canal_url: str
    url: str
    licenca: str
    licenca_url: str
    motivo: str
    alertas: list[str]
    conferido: bool
    credito: str
    arquivo: str
    licenca_no_youtube: str = ""
    publicado_em: str = ""
    descricao: str = ""
    """Texto do vídeo no dia do download: é onde o autor diz como quer ser citado. Fica fora do CSV."""


class Registro:
    def __init__(self, pasta: Path):
        self.jsonl = pasta / "registro.jsonl"
        self.csv = pasta / "registro.csv"
        self._trava = threading.Lock()

    def anotar(self, entrada: Entrada) -> bool:
        """Grava a entrada. Devolve False se só a cópia em CSV não pôde ser atualizada."""
        with self._trava:
            self.jsonl.parent.mkdir(parents=True, exist_ok=True)
            with self.jsonl.open("ab+") as arquivo:
                # Queda de energia pode deixar a última linha sem fim; sem isto a nova grudaria nela.
                if arquivo.seek(0, os.SEEK_END):
                    arquivo.seek(-1, os.SEEK_END)
                    if arquivo.read(1) != b"\n":
                        arquivo.write(b"\n")
                arquivo.write(json.dumps(asdict(entrada), ensure_ascii=False).encode("utf-8") + b"\n")
            return self._exportar_csv()

    def listar(self) -> list[Entrada]:
        """Entradas da mais nova para a mais antiga. Linha danificada é pulada, não derruba o resto."""
        try:
            # split e não splitlines: um título pode conter U+2028, que splitlines também quebra.
            # O resto é tolerância: queda de energia no meio de um acento, arquivo salvo de novo pelo Bloco de Notas.
            linhas = self.jsonl.read_text(encoding="utf-8-sig", errors="replace").split("\n")
        except FileNotFoundError:
            return []
        nomes = {campo.name for campo in fields(Entrada)}
        entradas = []
        for linha in linhas:
            try:
                dados = json.loads(linha)
                entradas.append(Entrada(**{nome: valor for nome, valor in dados.items() if nome in nomes}))
            except (ValueError, AttributeError, TypeError):
                continue
        return entradas[::-1]

    def _exportar_csv(self) -> bool:
        provisorio = self.csv.with_suffix(f".{os.getpid()}.tmp")  # a página e a linha de comando podem gravar juntas
        try:
            # utf-8-sig e ponto e vírgula: é o que o Excel em português abre certo com dois cliques.
            with provisorio.open("w", encoding="utf-8-sig", newline="") as saida:
                escritor = csv.writer(saida, delimiter=";")
                escritor.writerow(_COLUNAS.values())
                for entrada in self.listar():
                    escritor.writerow(_celula(getattr(entrada, campo)) for campo in _COLUNAS)
            substituir(provisorio, self.csv)
        except OSError:
            provisorio.unlink(missing_ok=True)
            return False
        return True


def _celula(valor: object) -> str:
    if isinstance(valor, bool):
        return "sim" if valor else "não"
    texto = " | ".join(valor) if isinstance(valor, list) else str(valor)
    # Título de vídeo é texto de terceiros: "=..." viraria fórmula ao abrir no Excel.
    return "'" + texto if texto[:1] in ("=", "+", "-", "@", "\t", "\r") else texto
