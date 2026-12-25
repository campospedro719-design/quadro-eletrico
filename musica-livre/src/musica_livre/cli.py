"""Linha de comando. Sem argumento nenhum, abre a página."""

from __future__ import annotations

import argparse
import os
import sys
import traceback
import webbrowser
from datetime import datetime
from pathlib import Path

from . import __version__, diagnostico, links
from .autorizacoes import CANAL, FUNDAMENTOS, VIDEO
from .erros import ErroParaUsuario
from .licenca import BLOQUEADO, CONFERIR, LIBERADO
from .motor import FORMATOS, Ficha, Motor, PedeConferencia, Resultado
from .web import PORTA_PADRAO, criar_servidor

_SITUACOES = {LIBERADO: "LIBERADA", CONFERIR: "CONFIRA ANTES", BLOQUEADO: "BLOQUEADA"}


def _pasta(texto: str) -> Path:
    # No Windows, a barra anula a aspa de fechamento: "E:\" chega como E:" e engole o que vier depois.
    if '"' in texto:
        raise argparse.ArgumentTypeError(r'escreva duas barras no fim da pasta: "E:\\"')
    return Path(texto)


def pasta_padrao() -> Path:
    return Path(os.environ.get("MUSICA_LIVRE_PASTA") or Path.home() / "Music" / "Musica Livre")


def main(argumentos: list[str] | None = None) -> int:
    for saida in (sys.stdout, sys.stderr):
        # Título com emoji derrubaria o programa quando a saída vai para um arquivo no Windows.
        if hasattr(saida, "reconfigure"):
            saida.reconfigure(errors="replace")
    opcoes = _ler_argumentos(argumentos)
    try:
        return opcoes.funcao(Motor(opcoes.pasta.expanduser()), opcoes)
    except (ErroParaUsuario, OSError) as erro:
        print(f"Erro: {erro}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130


def _ler_argumentos(argumentos: list[str] | None) -> argparse.Namespace:
    leitor = argparse.ArgumentParser(
        prog="musica-livre", description="Baixa músicas do YouTube só quando a licença permite. Sem comando, abre a página local."
    )
    leitor.add_argument("--version", action="version", version=__version__)
    leitor.add_argument("--pasta", type=_pasta, default=pasta_padrao(), help="onde guardar músicas e registros (padrão: %(default)s)")
    comandos = leitor.add_subparsers(metavar="COMANDO")

    def comando(nome: str, funcao, ajuda: str) -> argparse.ArgumentParser:
        novo = comandos.add_parser(nome, help=ajuda, description=ajuda)
        novo.add_argument("--pasta", type=_pasta, default=argparse.SUPPRESS, help="onde guardar músicas e registros")
        novo.set_defaults(funcao=funcao)
        return novo

    pagina = comando("pagina", _pagina, "Abre a página no navegador.")
    pagina.add_argument("--porta", type=int, default=PORTA_PADRAO)
    pagina.add_argument("--sem-navegador", action="store_true", help="só mostra o endereço")
    leitor.set_defaults(funcao=_pagina, porta=PORTA_PADRAO, sem_navegador=False)

    verificar = comando("verificar", _verificar, "Mostra a licença sem baixar.")
    verificar.add_argument("links", nargs="+", metavar="LINK")

    baixar = comando("baixar", _baixar, "Confere a licença e baixa o que estiver liberado.")
    baixar.add_argument("links", nargs="+", metavar="LINK")
    baixar.add_argument("--formato", choices=FORMATOS, default="mp3")
    baixar.add_argument("--conferi", action="store_true", help="assume que você conferiu os vídeos que pedem conferência")

    autorizar = comando("autorizar", _autorizar, "Registra que você tem direito sobre um vídeo ou canal.")
    autorizar.add_argument("link", metavar="LINK", help="link de um vídeo")
    autorizar.add_argument("--fundamento", choices=FUNDAMENTOS, required=True)
    autorizar.add_argument("--comprovante", required=True, help="link da licença, e-mail do titular com data, nº do contrato")
    autorizar.add_argument("--canal", action="store_true", help="vale para todos os vídeos do canal, não só para este")
    autorizar.add_argument(
        "--morte-do-autor",
        type=int,
        metavar="ANO",
        help="domínio público: ano em que morreu o último autor ou, se ele é desconhecido, da primeira publicação",
    )
    autorizar.add_argument("--ano-da-gravacao", type=int, metavar="ANO", help="domínio público: ano desta gravação")

    comando("autorizacoes", _autorizacoes, "Lista as autorizações registradas.")
    comando("historico", _historico, "Lista o que já foi baixado, com o crédito de cada música.")
    teste = comando("diagnostico", _diagnostico, "Testa a instalação e a leitura de licença no YouTube.")
    teste.add_argument("--sem-rede", action="store_true", help="testa só a instalação")
    return leitor.parse_args(argumentos)


def _pagina(motor: Motor, opcoes: argparse.Namespace) -> int:
    servidor = criar_servidor(motor, opcoes.porta)
    print(f"Música Livre aberta em {servidor.endereco}")
    print(f"As músicas ficam em {motor.pasta}")
    print("Para encerrar, feche esta janela.")
    if not opcoes.sem_navegador:
        webbrowser.open(servidor.endereco)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        servidor.server_close()
    return 0


def _verificar(motor: Motor, opcoes: argparse.Namespace) -> int:
    videos, ignorados = _videos(motor, opcoes.links)
    situacoes = [BLOQUEADO] * ignorados
    for id_video in videos:
        try:
            ficha = motor.verificar(id_video)
        except ErroParaUsuario as erro:
            print(f"\nyoutu.be/{id_video}\n  ERRO: {erro}")
            situacoes.append(BLOQUEADO)
            continue
        _mostrar(ficha)
        situacoes.append(ficha.decisao.situacao)
    return 0 if all(s == LIBERADO for s in situacoes) else 1


def _baixar(motor: Motor, opcoes: argparse.Namespace) -> int:
    videos, falhas = _videos(motor, opcoes.links)
    a_conferir = False
    for id_video in videos:
        print(f"\nyoutu.be/{id_video}")
        try:
            resultado = motor.baixar(id_video, opcoes.formato, opcoes.conferi, _progresso)
        except Exception as erro:  # um vídeo com defeito não pode abandonar o resto da lista
            print(f"\r  Não baixou: {erro}")
            falhas += 1
            a_conferir = a_conferir or isinstance(erro, PedeConferencia)
            if not isinstance(erro, ErroParaUsuario):
                traceback.print_exc()
            continue
        _mostrar_resultado(resultado)
    if falhas:
        print(f"\n{falhas} não {'baixou' if falhas == 1 else 'baixaram'}.")
    if a_conferir:
        print("Para os que pedem conferência: abra o vídeo, confira e repita o comando com --conferi.")
    return 1 if falhas else 0


def _autorizar(motor: Motor, opcoes: argparse.Namespace) -> int:
    link = links.interpretar(opcoes.link)
    if link.tipo != links.VIDEO:
        raise ErroParaUsuario("Use o link de um vídeo. Para liberar o canal inteiro, junte --canal.")
    ficha = motor.autorizar(
        link.id,
        CANAL if opcoes.canal else VIDEO,
        opcoes.fundamento,
        opcoes.comprovante,
        morte_do_autor=opcoes.morte_do_autor,
        ano_da_gravacao=opcoes.ano_da_gravacao,
    )
    _mostrar(ficha)
    return 0


def _autorizacoes(motor: Motor, opcoes: argparse.Namespace) -> int:
    lista = motor.autorizacoes.listar()
    for item in lista:
        print(f"{item.registrada_em[:10]}  {item.tipo:5}  {item.nome}: {FUNDAMENTOS[item.fundamento]}. {item.comprovante}")
    if not lista:
        print("Nenhuma autorização registrada.")
    return 0


def _historico(motor: Motor, opcoes: argparse.Namespace) -> int:
    entradas = motor.registro.listar()
    for entrada in entradas:
        print(f"{datetime.fromisoformat(entrada.baixado_em):%d/%m/%Y %H:%M}  {entrada.arquivo}\n  {entrada.credito}")
    if not entradas:
        print("Nada baixado ainda.")
    return 0


def _diagnostico(motor: Motor, opcoes: argparse.Namespace) -> int:
    return diagnostico.executar(motor, com_rede=not opcoes.sem_rede)


def _videos(motor: Motor, textos: list[str]) -> tuple[list[str], int]:
    """Os vídeos de todos os links, com as playlists abertas, e quantos links ficaram de fora."""
    achados, erros = links.interpretar_varios(" ".join(textos))
    videos = []
    for link in achados:
        if link.tipo == links.VIDEO:
            videos.append(link.id)
            continue
        try:
            playlist = motor.playlist(link.id)
        except ErroParaUsuario as erro:
            erros.append(f"{links.url_da_playlist(link.id)}: {erro}")
            continue
        print(f"Playlist “{playlist.titulo}”: {len(playlist.itens)} de {playlist.total} músicas.")
        videos += (item.id for item in playlist.itens)
    for erro in erros:
        print(f"Ignorado: {erro}", file=sys.stderr)
    if not videos:
        raise ErroParaUsuario("Nenhum link para processar.")
    return list(dict.fromkeys(videos)), len(erros)


def _mostrar(ficha: Ficha) -> None:
    decisao = ficha.decisao
    print(f"\n{ficha.titulo}\n  {ficha.canal}  {ficha.url}")
    print(f"  {_SITUACOES[decisao.situacao]}: {decisao.motivo}")
    for alerta in decisao.alertas:
        print(f"  - {alerta}")
    if decisao.licenca and decisao.licenca.url:
        print(f"  {decisao.licenca.nome}: {decisao.licenca.uso} {decisao.licenca.url}")
    for grupo in ficha.alternativas:
        print(f"  {grupo.nome}:")
        for fonte in grupo.fontes:
            print(f"    {fonte.nome}: {fonte.url}")


def _mostrar_resultado(resultado: Resultado) -> None:
    print(f"\r  {'Já estava na pasta' if resultado.ja_existia else 'Baixada'}: {resultado.arquivo}".ljust(40))
    print(f"  Crédito: {resultado.credito}")
    for aviso in resultado.avisos:
        print(f"  Aviso: {aviso}")


def _progresso(etapa: str, percentual: float | None) -> None:
    if sys.stdout.isatty():
        print(f"\r  {etapa}{'...' if percentual is None else f' {percentual:3.0f}%'}".ljust(40), end="", flush=True)
