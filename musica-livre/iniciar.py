"""Prepara o ambiente e abre o programa. É o que o iniciar.bat e o iniciar.sh chamam.

As dependências ficam em .musica-livre, na pasta do usuário. Aqui ao lado, seriam 4 mil
arquivos para o OneDrive sincronizar. O programa em si roda direto desta pasta.
"""

import contextlib
import http.client
import os
import subprocess
import sys
import time
import venv
import webbrowser
from pathlib import Path

# abspath e não resolve(): em unidade de rede, resolve() troca a letra pelo endereço do servidor.
PROJETO = Path(os.path.abspath(__file__)).parent
CASA = Path.home() / ".musica-livre"
AMBIENTE = CASA / "venv"
PYTHON = AMBIENTE / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
CARIMBO = AMBIENTE / "dependencias.txt"
PORTA = 8765  # a mesma de musica_livre.web


def main(argumentos):
    if sys.version_info < (3, 11):
        print("Este programa precisa do Python 3.11 ou mais novo: https://www.python.org/downloads/")
        return 1
    dependencias = ler_dependencias()
    with uma_janela_por_vez():
        if not argumentos and mostrar_o_que_esta_aberto():
            return 0
        if not argumentos and CARIMBO.exists():
            atualizar(dependencias)
        if not instalado(dependencias) and not instalar(dependencias):
            return 1
        # De novo: a primeira janela solta a trava antes de a página dela responder.
        if not argumentos and mostrar_o_que_esta_aberto():
            return 0
    try:
        comando = [PYTHON, "-m", "musica_livre", *argumentos]
        return subprocess.call(comando, env={**os.environ, "PYTHONPATH": str(PROJETO / "src")})
    except KeyboardInterrupt:
        return 0


def ler_dependencias():
    import tomllib  # existe a partir do Python 3.11, conferido acima

    with open(PROJETO / "pyproject.toml", "rb") as arquivo:
        return tomllib.load(arquivo)["project"]["dependencies"]


def mostrar_o_que_esta_aberto():
    if not ja_aberto():
        return False
    print("O programa já está aberto. Mostrando a página no navegador.")
    webbrowser.open(f"http://127.0.0.1:{PORTA}/")
    return True


def ja_aberto():
    conexao = http.client.HTTPConnection("127.0.0.1", PORTA, timeout=0.5)
    try:
        conexao.request("GET", "/")
        return conexao.getresponse().getheader("Server", "").startswith("MusicaLivre")
    except (OSError, http.client.HTTPException):
        return False
    finally:
        conexao.close()


def instalado(dependencias):
    """O carimbo acusa dependência que mudou; o teste, Python removido, instalação pela metade e ffmpeg levado pelo antivírus."""
    teste = "import pathlib, truststore, yt_dlp, imageio_ffmpeg; next(pathlib.Path(imageio_ffmpeg.__file__).parent.glob('binaries/ffmpeg*'))"
    try:
        if CARIMBO.read_text(encoding="utf-8") != "\n".join(dependencias):
            return False
        return subprocess.run([PYTHON, "-c", teste], capture_output=True).returncode == 0
    except OSError:
        return False


def instalar(dependencias):
    print("Preparando o programa: baixa cerca de 90 MB e ocupa 260 MB. Das próximas vezes ele abre em segundos.")
    try:
        venv.create(AMBIENTE, clear=True, with_pip=True)
        feito = pip(*dependencias) == 0
    except (OSError, subprocess.CalledProcessError) as erro:
        print(erro)
        feito = False
    if not feito:
        print("\nA instalação não terminou. Confira a internet, feche outras janelas do Música Livre e abra de novo.")
        print("Se o Python deste computador for recém-lançado, instale o 3.14: https://www.python.org/downloads/")
        return False
    CARIMBO.write_text("\n".join(dependencias), encoding="utf-8")
    return True


def atualizar(dependencias):
    """O YouTube muda toda hora e só um yt-dlp em dia acompanha."""
    print("Procurando versão nova do yt-dlp. Sem internet, o programa abre com a que já tem.")
    alvos = [d for d in dependencias if d.startswith("yt-dlp")]
    try:
        feito = pip("--quiet", "--upgrade", "--retries", "0", "--timeout", "5", *alvos, limite=90) == 0
    except (OSError, subprocess.TimeoutExpired):
        feito = False
    if not feito:
        print("Não deu para atualizar agora. Abrindo com a versão que já está instalada.")


def pip(*argumentos, limite=None):
    # Sem cache: seriam 90 MB em outra pasta, que ninguém lembraria de apagar ao desinstalar.
    comando = [PYTHON, "-m", "pip", "install", "--disable-pip-version-check", "--no-input", "--no-cache-dir", "--only-binary", ":all:"]
    return subprocess.call([*comando, *argumentos], timeout=limite)


@contextlib.contextmanager
def uma_janela_por_vez():
    """Quem clica de novo enquanto a primeira janela instala espera a vez, em vez de estragar a instalação."""
    CASA.mkdir(exist_ok=True)
    with open(CASA / "trava", "wb") as trava:
        esperando = False
        while not travar(trava):
            if not esperando:
                print("Outra janela do Música Livre está preparando o programa. Aguardando...")
                esperando = True
            time.sleep(1)
        yield


def travar(arquivo):
    """O sistema solta a trava quando o arquivo fecha, mesmo que a janela seja fechada no meio."""
    try:
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(arquivo.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(arquivo, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
