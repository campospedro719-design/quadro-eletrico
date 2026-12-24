"""Testa a instalação e se a leitura de licença ainda funciona no YouTube de hoje."""

from __future__ import annotations

import platform
import tempfile
from collections.abc import Callable
from importlib.metadata import version

from . import __version__
from .erros import ErroParaUsuario
from .licenca import LIBERADO
from .motor import Motor

# Vídeos marcados há anos como Creative Commons. Nenhum é música. São dois porque o dono de um
# deles pode mudar a marcação; os dois falharem juntos indica que a leitura quebrou.
_REFERENCIAS = {"aqz-KE-bpKQ": "Big Buck Bunny, da Blender Foundation", "M4gD1WSo5mA": "aula do CopyrightX, de Harvard"}


def executar(motor: Motor, com_rede: bool = True) -> int:
    print(f"Música Livre {__version__}, Python {platform.python_version()}, yt-dlp {version('yt-dlp')}, {platform.platform()}")
    problemas = motor.problemas()
    for problema in problemas:
        print(f"FALHA  {problema}")
    if not problemas:
        print("ok     ffmpeg e Deno abrem")

    testes = [(f"pasta das músicas aceita gravação: {motor.pasta}", lambda: _gravar(motor))]
    if com_rede:
        testes.append(("licença lida no YouTube", lambda: _ler_referencias(motor)))
    falhas = len(problemas) + sum(not _testar(nome, teste) for nome, teste in testes)
    print("Tudo certo." if not falhas else f"{falhas} {'problema encontrado' if falhas == 1 else 'problemas encontrados'}.")
    return 1 if falhas else 0


def _testar(nome: str, teste: Callable[[], None]) -> bool:
    try:
        teste()
    except (ErroParaUsuario, OSError) as erro:
        print(f"FALHA  {nome}: {erro}")
        return False
    print(f"ok     {nome}")
    return True


def _gravar(motor: Motor) -> None:
    motor.pasta.mkdir(parents=True, exist_ok=True)
    tempfile.TemporaryFile(dir=motor.pasta).close()


def _ler_referencias(motor: Motor) -> None:
    respostas = []
    for id_video, nome in _REFERENCIAS.items():
        try:
            decisao = motor.verificar(id_video).decisao
        except ErroParaUsuario as erro:
            respostas.append(f"{nome}: {erro}")
            continue
        if decisao.situacao == LIBERADO:
            return
        respostas.append(f"{nome}: {decisao.motivo}")
    raise ErroParaUsuario(" ".join(respostas))
