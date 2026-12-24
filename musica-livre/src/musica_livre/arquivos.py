"""Gravação de arquivos com os tropeços do Windows."""

import os
import time
from pathlib import Path

_TENTATIVAS = 10
_ESPERA = 0.2


def substituir(origem: Path, destino: Path) -> None:
    """Troca `destino` por `origem` de uma vez. O antivírus segura por instantes o arquivo recém-criado."""
    for restantes in reversed(range(_TENTATIVAS)):
        try:
            os.replace(origem, destino)
            return
        except PermissionError:
            if not restantes:
                raise
            time.sleep(_ESPERA)
