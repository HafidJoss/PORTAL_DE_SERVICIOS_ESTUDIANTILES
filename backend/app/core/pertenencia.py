"""Validación transversal de pertenencia apoderado–estudiante (DA05, ADR-004).

Se inyecta como dependencia de FastAPI: en producción consulta `vinculoApoderado` a través del
`DirectorioPersonas` registrado; las pruebas de módulos aún sin BD pueden sustituirla con
`verificador_desde_mapa`.
"""

import uuid
from collections.abc import Callable

from fastapi import Depends
from sqlalchemy.orm import Session

from app.core.database import obtener_sesion_bd
from app.core.directorio import obtener_directorio
from app.core.errores import ErrorAplicacion

VerificadorPertenencia = Callable[[str | None, str | None], None]


def _denegar() -> ErrorAplicacion:
    return ErrorAplicacion(
        title="Acceso no autorizado",
        detail="El estudiante solicitado no está vinculado a este apoderado.",
        status_code=403,
        error_type="https://portal.mariscal.edu.pe/problemas/acceso-denegado",
    )


def _como_uuid(valor: str) -> uuid.UUID:
    try:
        return uuid.UUID(valor)
    except ValueError as error:
        raise _denegar() from error


def verificador_desde_bd(sesion: Session) -> VerificadorPertenencia:
    def verificar(apoderado_id: str | None, estudiante_id: str | None) -> None:
        if apoderado_id is None:
            return
        vinculados = obtener_directorio().estudiantes_de_apoderado(sesion, _como_uuid(apoderado_id))
        if not vinculados:
            raise _denegar()
        if estudiante_id is not None and _como_uuid(estudiante_id) not in vinculados:
            raise _denegar()

    return verificar


def verificador_desde_mapa(mapa: dict[str, set[str]]) -> VerificadorPertenencia:
    """Verificador en memoria para pruebas de contrato de módulos que aún responden con datos fijos."""

    def verificar(apoderado_id: str | None, estudiante_id: str | None) -> None:
        if apoderado_id is None:
            return
        vinculados = mapa.get(apoderado_id, set())
        if not vinculados or (estudiante_id is not None and estudiante_id not in vinculados):
            raise _denegar()

    return verificar


def obtener_verificador_pertenencia(sesion: Session = Depends(obtener_sesion_bd)) -> VerificadorPertenencia:
    return verificador_desde_bd(sesion)
