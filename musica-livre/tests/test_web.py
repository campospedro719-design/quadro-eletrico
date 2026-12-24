"""O servidor local só pode obedecer à página que ele mesmo entregou."""

import http.client
import json
import re
import threading
import time

import pytest

from musica_livre import web
from musica_livre.autorizacoes import Autorizacoes
from musica_livre.erros import ErroParaUsuario
from musica_livre.registro import Registro

ID = "M4gD1WSo5mA"


class Resposta:
    def __init__(self, **dados):
        self.dados = dados

    def como_dict(self):
        return self.dados


class MotorFalso:
    def __init__(self, pasta):
        self.pasta = pasta
        self.autorizacoes = Autorizacoes(pasta / "autorizacoes.json")
        self.registro = Registro(pasta)
        self.pedidos = []

    def problemas(self):
        return []

    def verificar(self, id_video):
        if id_video == "explode":
            raise RuntimeError("falha inesperada")
        return Resposta(id=id_video, situacao="liberado")

    def baixar(self, id_video, formato, conferido, progredir):
        self.pedidos.append((id_video, formato, conferido))
        if id_video == "bloqueado":
            raise ErroParaUsuario("Licença padrão do YouTube.")
        progredir("Baixando", 50.0)
        return Resposta(arquivo="musica.mp3", credito="crédito", ja_existia=False, avisos=[])


@pytest.fixture
def servidor(tmp_path):
    servidor = web.criar_servidor(MotorFalso(tmp_path), 0)
    threading.Thread(target=servidor.serve_forever, args=(0.01,), daemon=True).start()
    yield servidor
    servidor.shutdown()
    servidor.server_close()


def pedir(servidor, metodo, caminho, dados=None, corpo=None, **cabecalhos):
    conexao = http.client.HTTPConnection("127.0.0.1", servidor.server_port, timeout=5)
    corpo = json.dumps(dados).encode() if dados is not None else corpo
    padrao = {"X-Codigo": servidor.codigo}
    cabecalhos = {**padrao, **{nome.replace("_", "-"): valor for nome, valor in cabecalhos.items()}}
    conexao.request(metodo, caminho, corpo, {n: v for n, v in cabecalhos.items() if v is not None})
    resposta = conexao.getresponse()
    conteudo = resposta.read()
    conexao.close()
    return resposta, conteudo


def esperar_tarefa(servidor, codigo):
    for _ in range(100):
        estado = json.loads(pedir(servidor, "GET", f"/api/tarefa?id={codigo}")[1])
        if estado["estado"] in ("pronto", "erro"):
            return estado
        time.sleep(0.02)
    raise AssertionError("a tarefa não terminou")


def test_so_escuta_neste_computador(servidor):
    assert servidor.server_address[0] == "127.0.0.1"


def test_pagina_recebe_o_codigo_e_a_politica_de_seguranca(servidor):
    resposta, conteudo = pedir(servidor, "GET", "/", X_Codigo=None)
    assert resposta.status == 200
    assert re.search(rb'name="codigo" content="([^"]+)"', conteudo).group(1).decode() == servidor.codigo
    assert b"{{" not in conteudo
    politica = resposta.headers["Content-Security-Policy"]
    assert "default-src 'none'" in politica and "unsafe" not in politica and "frame-ancestors 'none'" in politica


@pytest.mark.parametrize("arquivo", ["/app.js", "/estilo.css"])
def test_arquivos_da_pagina(servidor, arquivo):
    resposta, conteudo = pedir(servidor, "GET", arquivo, X_Codigo=None)
    assert resposta.status == 200 and conteudo


@pytest.mark.parametrize("caminho", ["/../motor.py", "/motor.py", "/pagina/index.html", "/index.html", "//etc/passwd", "/app.js/x"])
def test_nenhum_outro_arquivo_e_servido(servidor, caminho):
    assert pedir(servidor, "GET", caminho)[0].status == 404


@pytest.mark.parametrize("codigo", [None, "", "errado", "ação"])
def test_api_recusa_quem_nao_tem_o_codigo(servidor, codigo):
    codigo = codigo.encode() if codigo else codigo
    resposta, _ = pedir(servidor, "POST", "/api/baixar", {"id": ID, "formato": "mp3"}, X_Codigo=codigo)
    assert resposta.status == 403
    assert servidor.api.motor.pedidos == []


@pytest.mark.parametrize("host", ["exemplo.net", "exemplo.net:8765", "127.0.0.1", "127.0.0.1.exemplo.net", ""])
def test_dominio_externo_apontado_para_ca_e_recusado(servidor, host):
    for caminho in ("/", "/api/estado"):
        resposta, conteudo = pedir(servidor, "GET", caminho, Host=host)
        assert resposta.status == 403
        assert servidor.codigo.encode() not in conteudo


def test_localhost_tambem_serve(servidor):
    assert pedir(servidor, "GET", "/api/estado", Host=f"localhost:{servidor.server_port}")[0].status == 200


@pytest.mark.parametrize("corpo", [b"nao e json", b"[1, 2]", b"\xff\xfe"])
def test_corpo_malformado(servidor, corpo):
    assert pedir(servidor, "POST", "/api/verificar", corpo=corpo)[0].status == 400


@pytest.mark.parametrize("dados", [{}, {"id": None}, {"id": 5}, {"id": ["x"]}])
def test_campo_faltando_ou_de_tipo_errado(servidor, dados):
    resposta, conteudo = pedir(servidor, "POST", "/api/verificar", dados)
    assert resposta.status == 400
    assert "id" in json.loads(conteudo)["erro"]


@pytest.mark.parametrize("tamanho", ["-1", "abc", str(web.CORPO_MAXIMO + 1)])
def test_tamanho_de_corpo_absurdo(servidor, tamanho):
    assert pedir(servidor, "POST", "/api/verificar", Content_Length=tamanho)[0].status == 413


def test_metodo_trocado_nao_executa(servidor):
    assert pedir(servidor, "GET", f"/api/baixar?id={ID}&formato=mp3")[0].status == 404
    assert servidor.api.motor.pedidos == []


def test_erro_inesperado_vira_mensagem_e_o_servidor_continua(servidor, capsys):
    resposta, conteudo = pedir(servidor, "POST", "/api/verificar", {"id": "explode"})
    assert resposta.status == 500 and "falha inesperada" in json.loads(conteudo)["erro"]
    assert pedir(servidor, "POST", "/api/verificar", {"id": ID})[0].status == 200


def test_download_do_inicio_ao_fim(servidor):
    _, conteudo = pedir(servidor, "POST", "/api/baixar", {"id": ID, "formato": "mp3", "conferido": True})
    estado = esperar_tarefa(servidor, json.loads(conteudo)["tarefa"])
    assert estado["resultado"]["arquivo"] == "musica.mp3"
    assert servidor.api.motor.pedidos == [(ID, "mp3", True)]


@pytest.mark.parametrize("valor", ["sim", "true", 1, None])
def test_conferido_so_vale_se_for_verdadeiro_de_verdade(servidor, valor):
    _, conteudo = pedir(servidor, "POST", "/api/baixar", {"id": ID, "formato": "mp3", "conferido": valor})
    esperar_tarefa(servidor, json.loads(conteudo)["tarefa"])
    assert servidor.api.motor.pedidos == [(ID, "mp3", False)]


def test_download_recusado_informa_e_a_fila_segue(servidor):
    _, conteudo = pedir(servidor, "POST", "/api/baixar", {"id": "bloqueado", "formato": "mp3"})
    estado = esperar_tarefa(servidor, json.loads(conteudo)["tarefa"])
    assert (estado["estado"], estado["erro"]) == ("erro", "Licença padrão do YouTube.")
    _, conteudo = pedir(servidor, "POST", "/api/baixar", {"id": ID, "formato": "mp3"})
    assert esperar_tarefa(servidor, json.loads(conteudo)["tarefa"])["estado"] == "pronto"


def test_porta_ocupada_usa_outra(servidor, tmp_path):
    outro = web.criar_servidor(MotorFalso(tmp_path), servidor.server_port)
    assert outro.server_port != servidor.server_port
    outro.server_close()
