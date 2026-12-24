"""Antivírus e rede de empresa que filtram a internet reassinam as páginas com um certificado próprio.

Ele só está na lista do sistema. O programa precisa aceitar o que o sistema aceita, e nada além disso.
"""

import hashlib
import http.server
import os
import ssl
import subprocess
import sys
import threading
from pathlib import Path

import pytest
import trustme
import truststore

ABRIR = """
import sys, yt_dlp
from musica_livre import youtube
with youtube._traduzindo_erros(), yt_dlp.YoutubeDL(youtube._opcoes()) as ydl:
    print(ydl.urlopen(sys.argv[1]).read().decode())
"""


class Pagina(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Length", "6")
        self.end_headers()
        self.wfile.write(b"entrou")

    def log_message(self, *_): ...


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    """Endereço de um site e o certificado de quem o assinou, que nenhum computador conhece."""
    raiz = trustme.CA()
    truststore.extract_from_ssl()  # o servidor precisa do ssl comum; o programa testado roda em outro processo
    contexto = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    raiz.issue_cert("localhost").configure_cert(contexto)
    truststore.inject_into_ssl()
    arquivo = tmp_path_factory.mktemp("certificado") / "raiz.pem"
    raiz.cert_pem.write_to_path(arquivo)
    servidor = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Pagina)
    servidor.socket = contexto.wrap_socket(servidor.socket, server_side=True)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    yield f"https://localhost:{servidor.server_port}/", arquivo
    servidor.shutdown()
    servidor.server_close()


@pytest.fixture
def na_lista_do_sistema(site):
    """Põe o certificado na lista do sistema e devolve o que o programa precisa para vê-la."""
    _, arquivo = site
    if sys.platform == "linux":
        yield {"SSL_CERT_FILE": str(arquivo)}
    elif sys.platform == "win32" and os.environ.get("GITHUB_ACTIONS") == "true":
        subprocess.run(["certutil", "-f", "-addstore", "Root", arquivo], check=True, capture_output=True)
        yield {}
        digital = hashlib.sha1(ssl.PEM_cert_to_DER_cert(arquivo.read_text())).hexdigest()
        subprocess.run(["certutil", "-delstore", "Root", digital], check=True, capture_output=True)
    else:
        pytest.skip("mexeria nos certificados deste computador")


def abrir(endereco, **ambiente):
    ambiente = {**os.environ, "PYTHONPATH": str(Path(__file__).parents[1] / "src"), "PYTHONUTF8": "1", "NO_PROXY": "localhost", **ambiente}
    return subprocess.run([sys.executable, "-c", ABRIR, endereco], env=ambiente, capture_output=True, encoding="utf-8")


def test_recusa_certificado_que_o_sistema_nao_conhece(site):
    resposta = abrir(site[0])
    assert "não passou na conferência de segurança" in resposta.stderr
    assert "entrou" not in resposta.stdout


def test_aceita_certificado_que_o_sistema_conhece(site, na_lista_do_sistema):
    resposta = abrir(site[0], **na_lista_do_sistema)
    assert resposta.stdout.strip() == "entrou", resposta.stderr
