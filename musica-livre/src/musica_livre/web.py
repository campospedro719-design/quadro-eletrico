"""Página local. Atende só este computador.

Um servidor em 127.0.0.1 fica ao alcance de qualquer site aberto no navegador. Por isso
toda chamada à API exige um código sorteado a cada início, que só a nossa página recebe,
e o cabeçalho Host é conferido para barrar domínio externo apontado para 127.0.0.1.
"""

from __future__ import annotations

import json
import os
import queue
import secrets
import subprocess
import sys
import threading
import traceback
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import links
from .erros import ErroParaUsuario
from .motor import Motor

PORTA_PADRAO = 8765
CORPO_MAXIMO = 64 * 1024

_ESTATICOS = {
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/estilo.css": ("estilo.css", "text/css; charset=utf-8"),
}
_POLITICA = (
    "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
    "img-src 'self' data: https://i.ytimg.com; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
)


class Tarefas:
    """Fila de downloads, um por vez para não sobrecarregar o YouTube."""

    def __init__(self, motor: Motor):
        self._motor = motor
        self._fila: queue.Queue[tuple[str, str, str, bool]] = queue.Queue()
        self._estados: dict[str, dict] = {}
        self._trava = threading.Lock()
        threading.Thread(target=self._trabalhar, daemon=True, name="downloads").start()

    def iniciar(self, id_video: str, formato: str, conferido: bool) -> str:
        codigo = secrets.token_hex(8)
        with self._trava:
            self._estados[codigo] = {"estado": "fila", "etapa": "Na fila", "percentual": None}
        self._fila.put((codigo, id_video, formato, conferido))
        return codigo

    def ver(self, codigo: str) -> dict:
        with self._trava:
            if codigo not in self._estados:
                raise ErroParaUsuario("Este download não existe mais. Verifique o link de novo.")
            return dict(self._estados[codigo])

    def _atualizar(self, codigo: str, **mudancas) -> None:
        with self._trava:
            self._estados[codigo].update(mudancas)

    def _trabalhar(self) -> None:
        while True:
            codigo, id_video, formato, conferido = self._fila.get()

            def progredir(etapa: str, percentual: float | None, codigo: str = codigo) -> None:
                self._atualizar(codigo, estado="baixando", etapa=etapa, percentual=percentual)

            try:
                progredir("Conferindo a licença", None)
                resultado = self._motor.baixar(id_video, formato, conferido, progredir)
                self._atualizar(codigo, estado="pronto", etapa="Pronto", percentual=100, resultado=asdict(resultado))
            except ErroParaUsuario as erro:
                self._atualizar(codigo, estado="erro", erro=str(erro))
            except Exception as erro:  # a fila não pode morrer por causa de um download
                traceback.print_exc()
                self._atualizar(codigo, estado="erro", erro=f"Erro interno: {erro}")


class Api:
    """O que a página pode pedir. Recebe e devolve dicionários."""

    def __init__(self, motor: Motor):
        self.motor = motor
        self.tarefas = Tarefas(motor)
        self.rotas = {
            ("GET", "/api/estado"): self.estado,
            ("GET", "/api/tarefa"): self.tarefa,
            ("GET", "/api/historico"): self.historico,
            ("GET", "/api/autorizacoes"): self.autorizacoes,
            ("POST", "/api/links"): self.links,
            ("POST", "/api/playlist"): self.playlist,
            ("POST", "/api/verificar"): self.verificar,
            ("POST", "/api/baixar"): self.baixar,
            ("POST", "/api/autorizar"): self.autorizar,
            ("POST", "/api/desautorizar"): self.desautorizar,
            ("POST", "/api/abrir-pasta"): self.abrir_pasta,
        }

    def estado(self, dados: dict) -> dict:
        return {"pasta": str(self.motor.pasta), "problemas": self.motor.problemas()}

    def links(self, dados: dict) -> dict:
        achados, erros = links.interpretar_varios(_texto(dados, "texto"))
        return {"links": [{"tipo": a.tipo, "id": a.id, "lista": a.lista} for a in achados], "erros": erros}

    def playlist(self, dados: dict) -> dict:
        return asdict(self.motor.playlist(_texto(dados, "id")))

    def verificar(self, dados: dict) -> dict:
        return asdict(self.motor.verificar(_texto(dados, "id")))

    def baixar(self, dados: dict) -> dict:
        # A licença é conferida de novo dentro do motor: o que a página diz não libera nada.
        return {"tarefa": self.tarefas.iniciar(_texto(dados, "id"), _texto(dados, "formato"), dados.get("conferido") is True)}

    def tarefa(self, dados: dict) -> dict:
        return self.tarefas.ver(_texto(dados, "id"))

    def autorizar(self, dados: dict) -> dict:
        textos = [_texto(dados, campo) for campo in ("id", "tipo", "fundamento", "comprovante")]
        anos = {campo: _ano(dados, campo) for campo in ("morte_do_autor", "ano_da_gravacao")}
        return asdict(self.motor.autorizar(*textos, **anos))

    def autorizacoes(self, dados: dict) -> dict:
        return {"autorizacoes": [asdict(a) for a in self.motor.autorizacoes.listar()]}

    def desautorizar(self, dados: dict) -> dict:
        return {"removida": self.motor.autorizacoes.remover(_texto(dados, "tipo"), _texto(dados, "id"))}

    def historico(self, dados: dict) -> dict:
        entradas = [asdict(entrada) for entrada in self.motor.registro.listar()]
        for entrada in entradas:
            del entrada["descricao"]  # até 5 mil letras por música, que a página não mostra
        return {"entradas": entradas}

    def abrir_pasta(self, dados: dict) -> dict:
        abrir_pasta(self.motor.pasta)
        return {}


def _texto(dados: dict, campo: str) -> str:
    valor = dados.get(campo)
    if not isinstance(valor, str):
        raise ErroParaUsuario(f"Faltou informar: {campo}.")
    return valor


def _ano(dados: dict, campo: str) -> int | None:
    valor = str(dados.get(campo) or "").strip()
    if valor and not (valor.isascii() and valor.isdigit() and len(valor) == 4):
        raise ErroParaUsuario("Escreva o ano com quatro algarismos.")
    return int(valor) if valor else None


class Servidor(ThreadingHTTPServer):
    daemon_threads = True
    # No Windows, SO_REUSEADDR deixa dois programas escutarem a mesma porta ao mesmo tempo.
    allow_reuse_address = os.name != "nt"

    def __init__(self, motor: Motor, porta: int = PORTA_PADRAO):
        self.codigo = secrets.token_urlsafe(32)
        self.api = Api(motor)
        super().__init__(("127.0.0.1", porta), _Atendente)
        self.hosts = {f"127.0.0.1:{self.server_port}", f"localhost:{self.server_port}"}

    def handle_error(self, request, client_address) -> None:
        if not isinstance(sys.exception(), ConnectionError):  # a pessoa fechou ou recarregou a página no meio de um pedido
            super().handle_error(request, client_address)

    @property
    def endereco(self) -> str:
        return f"http://127.0.0.1:{self.server_port}/"


class _Atendente(BaseHTTPRequestHandler):
    server: Servidor
    protocol_version = "HTTP/1.1"
    server_version = "MusicaLivre"
    sys_version = ""
    timeout = 30

    def do_GET(self) -> None:
        self._atender("GET")

    def do_POST(self) -> None:
        self._atender("POST")

    def _atender(self, metodo: str) -> None:
        corpo = self._ler_corpo()
        if corpo is None:
            return
        if self.headers.get("Host", "").lower() not in self.server.hosts:
            self._responder_json(403, {"erro": "Endereço não reconhecido."})
            return

        partes = urlsplit(self.path)
        if partes.path.startswith("/api/"):
            self._atender_api(metodo, partes.path, partes.query, corpo)
        elif metodo == "GET" and partes.path == "/":
            pagina = _ler_estatico("index.html").replace(b"{{codigo}}", self.server.codigo.encode())
            self._responder(200, pagina, "text/html; charset=utf-8")
        elif metodo == "GET" and partes.path in _ESTATICOS:
            nome, tipo = _ESTATICOS[partes.path]
            self._responder(200, _ler_estatico(nome), tipo)
        else:
            self._responder_json(404, {"erro": "Não encontrado."})

    def _atender_api(self, metodo: str, caminho: str, consulta: str, corpo: bytes) -> None:
        if not secrets.compare_digest(self.headers.get("X-Codigo", "").encode(), self.server.codigo.encode()):
            self._responder_json(403, {"erro": "A página ficou desatualizada. Recarregue (F5)."})
            return
        funcao = self.server.api.rotas.get((metodo, caminho))
        if funcao is None:
            self._responder_json(404, {"erro": "Não encontrado."})
            return
        try:
            if metodo == "GET":
                dados = {nome: valores[0] for nome, valores in parse_qs(consulta).items()}
            else:
                dados = json.loads(corpo or b"{}")
                if not isinstance(dados, dict):
                    raise ValueError
        except ValueError:
            self._responder_json(400, {"erro": "Pedido malformado."})
            return
        try:
            self._responder_json(200, funcao(dados))
        except ErroParaUsuario as erro:
            self._responder_json(400, {"erro": str(erro)})
        except (ConnectionError, TimeoutError):
            raise
        except Exception as erro:
            traceback.print_exc()
            self._responder_json(500, {"erro": f"Erro interno: {erro}"})

    def _ler_corpo(self) -> bytes | None:
        """Lê o corpo antes de qualquer resposta: corpo não lido estragaria o pedido seguinte da conexão."""
        try:
            tamanho = int(self.headers.get("Content-Length", 0))
        except ValueError:
            tamanho = -1
        if "Transfer-Encoding" in self.headers or not 0 <= tamanho <= CORPO_MAXIMO:
            self.close_connection = True
            self._responder_json(413, {"erro": "Pedido grande demais."})
            return None
        return self.rfile.read(tamanho)

    def _responder_json(self, codigo: int, dados: dict) -> None:
        self._responder(codigo, json.dumps(dados, ensure_ascii=False).encode(), "application/json; charset=utf-8")

    def _responder(self, codigo: int, corpo: bytes, tipo: str) -> None:
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Content-Security-Policy", _POLITICA)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")
        if self.close_connection:
            self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(corpo)

    def log_message(self, formato: str, *args) -> None:
        """Sem registro de acesso no terminal: só erros interessam a quem usa."""


def _ler_estatico(nome: str) -> bytes:
    return files(__package__).joinpath("pagina", nome).read_bytes()


def criar_servidor(motor: Motor, porta: int = PORTA_PADRAO) -> Servidor:
    """Usa a porta pedida ou, se estiver ocupada, qualquer uma livre."""
    try:
        return Servidor(motor, porta)
    except OSError:
        return Servidor(motor, 0)


def abrir_pasta(pasta: Path) -> None:
    pasta.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        os.startfile(pasta)
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(pasta)])
