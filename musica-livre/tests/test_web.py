"""O servidor local só pode obedecer à página que ele mesmo entregou."""

import http.client
import json
import os
import re
import socket
import struct
import threading
import time

import pytest

from musica_livre import web
from musica_livre.autorizacoes import Autorizacoes
from musica_livre.erros import ErroParaUsuario
from musica_livre.licenca import LIBERADO, Decisao, licenca_cc
from musica_livre.motor import Ficha, Resultado
from musica_livre.registro import Entrada, Registro

ID = "M4gD1WSo5mA"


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
        return Ficha(id_video, "", "Música", "Canal", 60, Decisao(LIBERADO, "motivo", licenca_cc("by", "4.0"), ("alerta",)), [], {"mp3": Resultado("musica.mp3", "crédito")})

    def autorizar(self, *dados, **anos):
        self.pedidos.append((dados, anos))
        return self.verificar(ID)

    def baixar(self, id_video, formato, conferido, progredir):
        self.pedidos.append((id_video, formato, conferido))
        if id_video == "bloqueado":
            raise ErroParaUsuario("Licença padrão do YouTube.")
        progredir("Baixando", 50.0)
        return Resultado("musica.mp3", "crédito")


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
    assert "default-src 'none'" in politica and "frame-ancestors 'none'" in politica
    assert "script-src 'self'" in politica and "form-action 'none'" in politica and "base-uri 'none'" in politica
    assert resposta.headers["X-Content-Type-Options"] == "nosniff" and resposta.headers["Cache-Control"] == "no-store"
    assert "unsafe" not in politica and "*" not in politica


def test_codigo_muda_a_cada_inicio(servidor, tmp_path):
    outro = web.criar_servidor(MotorFalso(tmp_path), 0)
    outro.server_close()
    assert outro.codigo != servidor.codigo and len(outro.codigo) >= 32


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


def test_dominio_externo_recebe_uma_resposta_so(servidor):
    """Depois da recusa, nada mais pode ir pela conexão."""
    with socket.create_connection(("127.0.0.1", servidor.server_port), timeout=5) as conexao:
        conexao.sendall(b"GET / HTTP/1.1\r\nHost: exemplo.net\r\nConnection: close\r\n\r\n")
        resposta = b"".join(iter(lambda: conexao.recv(4096), b""))
    assert resposta.count(b"HTTP/1.1") == 1 and resposta.startswith(b"HTTP/1.1 403")
    assert servidor.codigo.encode() not in resposta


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


@pytest.mark.parametrize("cabecalho", ["Content-Length: 70000", "Transfer-Encoding: chunked"])
def test_pedido_escondido_no_corpo_recusado_nao_e_atendido(servidor, cabecalho):
    host = f"Host: 127.0.0.1:{servidor.server_port}"
    with socket.create_connection(("127.0.0.1", servidor.server_port), timeout=5) as conexao:
        conexao.sendall(f"POST /api/verificar HTTP/1.1\r\n{host}\r\n{cabecalho}\r\n\r\nGET / HTTP/1.1\r\n{host}\r\nConnection: close\r\n\r\n".encode())
        resposta = b""
        try:
            while parte := conexao.recv(65536):
                resposta += parte
        except ConnectionError:
            pass
    assert servidor.codigo.encode() not in resposta


def test_metodo_trocado_nao_executa(servidor):
    assert pedir(servidor, "GET", f"/api/baixar?id={ID}&formato=mp3")[0].status == 404
    assert servidor.api.motor.pedidos == []


def test_ficha_chega_inteira_na_pagina(servidor):
    ficha = json.loads(pedir(servidor, "POST", "/api/verificar", {"id": ID})[1])
    assert ficha["decisao"]["situacao"] == "liberado" and ficha["decisao"]["alertas"] == ["alerta"]
    assert ficha["decisao"]["licenca"]["nome"] == "CC BY 4.0"
    assert ficha["na_pasta"]["mp3"] == {"arquivo": "musica.mp3", "credito": "crédito", "ja_existia": False, "avisos": []}


@pytest.mark.parametrize(
    ("anos", "esperado"),
    [({}, (None, None)), ({"morte_do_autor": "", "ano_da_gravacao": " 1950 "}, (None, 1950)), ({"morte_do_autor": 1940}, (1940, None))],
)
def test_anos_do_dominio_publico(servidor, anos, esperado):
    dados = {"id": ID, "tipo": "video", "fundamento": "dominio-publico", "comprovante": "x", **anos}
    assert pedir(servidor, "POST", "/api/autorizar", dados)[0].status == 200
    ((textos, recebidos),) = servidor.api.motor.pedidos
    assert textos == (ID, "video", "dominio-publico", "x")
    assert (recebidos["morte_do_autor"], recebidos["ano_da_gravacao"]) == esperado


@pytest.mark.parametrize("ano", ["50", "19500", "abcd", "-950", "¹⁹⁵⁰", [1950]])
def test_ano_malformado(servidor, ano):
    dados = {"id": ID, "tipo": "video", "fundamento": "dominio-publico", "comprovante": "x", "ano_da_gravacao": ano}
    assert pedir(servidor, "POST", "/api/autorizar", dados)[0].status == 400
    assert servidor.api.motor.pedidos == []


def test_desautorizar_remove_de_verdade(servidor):
    autorizacoes = servidor.api.motor.autorizacoes
    for tipo in ("video", "canal"):
        autorizacoes.registrar(tipo, "x", "Nome", "proprio", "Gravação minha de 2024")
    assert json.loads(pedir(servidor, "POST", "/api/desautorizar", {"tipo": "canal", "id": "x"})[1]) == {"removida": True}
    assert [a.tipo for a in autorizacoes.listar()] == ["video"]
    assert json.loads(pedir(servidor, "POST", "/api/desautorizar", {"tipo": "canal", "id": "x"})[1]) == {"removida": False}


def test_historico_nao_carrega_as_descricoes(servidor):
    campos = dict.fromkeys(("id", "titulo", "canal", "canal_url", "url", "licenca", "licenca_url", "motivo", "credito", "arquivo"), "x")
    servidor.api.motor.registro.anotar(Entrada("2026-12-24T10:00:00-03:00", alertas=[], conferido=False, descricao="texto longo", **campos))
    (entrada,) = json.loads(pedir(servidor, "GET", "/api/historico")[1])["entradas"]
    assert entrada["titulo"] == "x" and "descricao" not in entrada


def test_erro_inesperado_vira_mensagem_e_o_servidor_continua(servidor, capsys):
    resposta, conteudo = pedir(servidor, "POST", "/api/verificar", {"id": "explode"})
    assert resposta.status == 500 and "falha inesperada" in json.loads(conteudo)["erro"]
    assert pedir(servidor, "POST", "/api/verificar", {"id": ID})[0].status == 200


def test_pagina_fechada_no_meio_de_um_pedido_nao_assusta_na_janela(servidor, capfd, monkeypatch):
    fechou, terminou = threading.Event(), threading.Event()
    motor = servidor.api.motor
    original = motor.verificar

    def verificar(id_video):
        fechou.wait(5)
        return original(id_video)

    monkeypatch.setattr(motor, "verificar", verificar)
    monkeypatch.setattr(servidor, "shutdown_request", lambda pedido: (type(servidor).shutdown_request(servidor, pedido), terminou.set()))
    conexao = http.client.HTTPConnection("127.0.0.1", servidor.server_port, timeout=5)
    conexao.request("POST", "/api/verificar", json.dumps({"id": ID}), {"X-Codigo": servidor.codigo})
    conexao.sock.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii" if os.name != "nt" else "hh", 1, 0))
    conexao.close()  # com SO_LINGER zerado, o fechamento é brusco, como o de uma aba fechada
    fechou.set()
    assert terminou.wait(5)
    assert "Traceback" not in capfd.readouterr().err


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
