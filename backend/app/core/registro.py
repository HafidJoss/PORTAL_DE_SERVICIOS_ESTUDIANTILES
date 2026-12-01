"""Salida de los logs de la aplicación (`portal.*`) hacia stdout para Cloud Logging (RF29, ADR-005).

Sin esta configuración, los `logger.info` de `portal.accesos` se pierden: el logger raíz de Python
solo emite WARNING o superior y uvicorn configura únicamente sus propios loggers. En Cloud Run, cada
línea JSON escrita en stdout llega a Cloud Logging como `jsonPayload`.
"""

import logging
import sys

_NOMBRE_RAIZ = "portal"


class _ManejadorStdout(logging.StreamHandler):
    """Escribe siempre en el `sys.stdout` vigente (pytest lo reemplaza en cada prueba)."""

    def __init__(self) -> None:
        super().__init__(sys.stdout)

    @property  # type: ignore[override]
    def stream(self):
        return sys.stdout

    @stream.setter
    def stream(self, _valor) -> None:
        pass


def configurar_registro(nivel: int = logging.INFO) -> None:
    """Envía los logs `portal.*` a stdout con el mensaje tal cual (los de accesos ya son JSON)."""
    raiz = logging.getLogger(_NOMBRE_RAIZ)
    raiz.setLevel(nivel)
    if not any(isinstance(manejador, _ManejadorStdout) for manejador in raiz.handlers):
        manejador = _ManejadorStdout()
        manejador.setFormatter(logging.Formatter("%(message)s"))
        raiz.addHandler(manejador)
