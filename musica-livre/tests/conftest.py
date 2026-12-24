"""YouTube de mentira. Só a leitura da página é trocada: yt-dlp, ffmpeg, rede local e arquivos são os de verdade."""

import http.server
import subprocess
import threading

import pytest
from yt_dlp.extractor.youtube import YoutubeIE, YoutubeTabIE

from musica_livre import youtube
from musica_livre.motor import Motor

CC = "Creative Commons Attribution license (reuse allowed)"
ID = "M4gD1WSo5mA"
CANAL_ID = "UC" + "a" * 22


class YoutubeFalso:
    def __init__(self, base: str, pedidos: list[str]):
        self.base = base
        self.pedidos = pedidos
        """Arquivos pedidos ao servidor de mídia. Vazia quer dizer que nada foi baixado."""
        self.leituras: list[str] = []
        self.paginas: dict[str, dict | Exception] = {}

    def publicar(self, id_video: str = ID, **dados) -> None:
        self.paginas[id_video] = {
            "id": id_video,
            "title": "Canção de teste",
            "description": "",
            "channel": "Canal Exemplo",
            "channel_id": CANAL_ID,
            "uploader": "Canal Exemplo",
            "license": CC,
            "upload_date": "20240131",
            "live_status": "not_live",
            "duration": 2,
            "thumbnails": [{"url": f"{self.base}/capa.jpg"}],
            "formats": [
                {"format_id": "140", "url": f"{self.base}/som.m4a", "ext": "m4a", "vcodec": "none", "acodec": "mp4a.40.2"},
                {"format_id": "251", "url": f"{self.base}/som.webm", "ext": "webm", "vcodec": "none", "acodec": "opus"},
            ],
            **dados,
        }


@pytest.fixture(scope="session")
def servidor_de_midia(tmp_path_factory):
    pasta = tmp_path_factory.mktemp("midia")

    def gerar(*argumentos):
        subprocess.run([youtube.ffmpeg(), "-v", "error", "-f", "lavfi", "-i", *argumentos], cwd=pasta, check=True)

    gerar("sine=duration=2", "-c:a", "libopus", "som.webm")
    gerar("sine=duration=2", "-c:a", "aac", "som.m4a")
    gerar("color=blue:size=320x180", "-frames:v", "1", "capa.jpg")
    (pasta / "estragada.jpg").write_bytes(b"isto nao e uma imagem")

    class Atendente(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *argumentos):
            super().__init__(*argumentos, directory=pasta)

        def do_GET(self):
            self.server.pedidos.append(self.path)
            if self.path == "/proibido":
                self.send_error(403)
            else:
                super().do_GET()

        def log_message(self, *argumentos): ...

    servidor = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Atendente)
    servidor.pedidos = []
    threading.Thread(target=servidor.serve_forever, args=(0.01,), daemon=True).start()
    yield servidor
    servidor.shutdown()
    servidor.server_close()


@pytest.fixture
def yt(servidor_de_midia, monkeypatch):
    servidor_de_midia.pedidos.clear()
    falso = YoutubeFalso(f"http://127.0.0.1:{servidor_de_midia.server_port}", servidor_de_midia.pedidos)

    def ler_pagina(extrator, url):
        codigo = extrator._match_id(url)
        falso.leituras.append(codigo)
        pagina = falso.paginas[codigo]
        if isinstance(pagina, Exception):
            raise pagina
        return dict(pagina)

    monkeypatch.setattr(YoutubeIE, "_real_extract", ler_pagina)
    monkeypatch.setattr(YoutubeTabIE, "_real_extract", ler_pagina)
    return falso


@pytest.fixture
def motor(tmp_path):
    return Motor(tmp_path / "Música Livre")
