"""Dependencias de FastAPI del módulo de institución (RF03–RF05, RF18, ADR-008)."""

from fastapi import Depends
from sqlalchemy.orm import Session

from app.core.database import obtener_sesion_bd
from app.core.directorio import obtener_directorio
from app.core.errores import ErrorAplicacion
from app.core.ocupacion import obtener_ocupacion
from app.modules.auditoria.dependencies import obtener_servicio_auditoria
from app.modules.auditoria.service import ServicioAuditoria

from .exceptions import InstitucionError
from .repository import RepositorioInstitucionBD
from .service import ServicioInstitucion


def error_http(error: InstitucionError) -> ErrorAplicacion:
    """Traduce una excepción de dominio de institución a Problem Details."""
    return ErrorAplicacion(
        title=error.titulo,
        detail=str(error),
        status_code=error.estado_http,
        error_type=error.tipo,
    )


def obtener_servicio_institucion(
    sesion: Session = Depends(obtener_sesion_bd),
    auditoria: ServicioAuditoria = Depends(obtener_servicio_auditoria),
) -> ServicioInstitucion:
    """Construye ServicioInstitucion ligado a la sesión transaccional de la petición."""
    return ServicioInstitucion(
        RepositorioInstitucionBD(sesion),
        sesion=sesion,
        auditoria=auditoria,
        directorio=obtener_directorio(),
        ocupacion=obtener_ocupacion(),
    )
