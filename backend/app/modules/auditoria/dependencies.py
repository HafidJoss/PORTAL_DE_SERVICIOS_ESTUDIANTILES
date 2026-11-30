"""Dependencias de FastAPI del módulo de auditoría (RF18, RF29, ADR-005, ADR-008)."""

from fastapi import Depends
from sqlalchemy.orm import Session

from app.core.database import obtener_sesion_bd
from app.core.errores import ErrorAplicacion

from .exceptions import AuditoriaError
from .repository import RepositorioAuditoriaBD
from .service import ServicioAuditoria


def error_http(error: AuditoriaError) -> ErrorAplicacion:
    """Traduce una excepción de dominio de auditoría a Problem Details."""
    return ErrorAplicacion(
        title=error.titulo,
        detail=str(error),
        status_code=error.estado_http,
        error_type=error.tipo,
    )


def obtener_servicio_auditoria(sesion: Session = Depends(obtener_sesion_bd)) -> ServicioAuditoria:
    """Construye ServicioAuditoria ligado a la sesión transaccional de la petición."""
    return ServicioAuditoria(RepositorioAuditoriaBD(sesion))
