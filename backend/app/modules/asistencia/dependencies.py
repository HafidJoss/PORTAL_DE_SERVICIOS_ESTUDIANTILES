"""Dependencias de FastAPI del módulo de asistencia (RF19, RF20, ADR-004, ADR-008)."""

import uuid
from dataclasses import dataclass

from fastapi import Depends
from sqlalchemy.orm import Session

from app.core.database import obtener_sesion_bd
from app.core.directorio import obtener_directorio
from app.core.errores import ErrorAplicacion
from app.core.ocupacion import obtener_contexto_escolar
from app.modules.auditoria.dependencies import obtener_servicio_auditoria
from app.modules.auditoria.service import ServicioAuditoria
from app.modules.identidad.dependencies import exigir_roles
from app.modules.identidad.service import UsuarioAutenticado
from app.modules.institucion.dependencies import obtener_servicio_institucion
from app.modules.institucion.service import ServicioInstitucion
from app.modules.matriculas.dependencies import obtener_servicio_matriculas
from app.modules.matriculas.service import ServicioMatriculas

from .exceptions import AsistenciaError
from .repository import RepositorioAsistenciaBD
from .service import ServicioAsistencia

_exigir_auxiliar = exigir_roles("auxiliar")


@dataclass(frozen=True)
class AuxiliarEnSeccion:
    """Contexto validado de un auxiliar operando sobre una de sus secciones asignadas."""

    actor: UsuarioAutenticado
    personal_id: uuid.UUID
    seccion_id: uuid.UUID


def error_http(error: AsistenciaError) -> ErrorAplicacion:
    """Traduce una excepción de dominio de asistencia a Problem Details (RFC 9457)."""
    return ErrorAplicacion(
        title=error.titulo,
        detail=str(error),
        status_code=error.estado_http,
        error_type=error.tipo,
    )


def obtener_servicio_asistencia(
    sesion: Session = Depends(obtener_sesion_bd),
    institucion: ServicioInstitucion = Depends(obtener_servicio_institucion),
    matriculas: ServicioMatriculas = Depends(obtener_servicio_matriculas),
    auditoria: ServicioAuditoria = Depends(obtener_servicio_auditoria),
) -> ServicioAsistencia:
    """Construye ServicioAsistencia compartiendo la sesión transaccional de la petición."""
    return ServicioAsistencia(
        RepositorioAsistenciaBD(sesion),
        institucion=institucion,
        matriculas=matriculas,
        auditoria=auditoria,
        sesion=sesion,
        directorio=obtener_directorio(),
        contexto_escolar=obtener_contexto_escolar(),
    )


def exigir_auxiliar_de_seccion(
    seccion_id: str,
    actor: UsuarioAutenticado = Depends(_exigir_auxiliar),
    sesion: Session = Depends(obtener_sesion_bd),
    institucion: ServicioInstitucion = Depends(obtener_servicio_institucion),
) -> AuxiliarEnSeccion:
    """Valida rol Auxiliar y pertenencia asignada a la sección solicitada (RF19, AC04)."""
    try:
        seccion_uuid = uuid.UUID(seccion_id.strip())
    except ValueError as err:
        raise ErrorAplicacion(
            title="Acceso denegado",
            detail="La sección solicitada no está asignada a este auxiliar.",
            status_code=403,
            error_type="urn:portal:error:asistencia:seccion-no-asignada",
        ) from err

    perfil = obtener_directorio().perfil_de_usuario(sesion, actor.id)
    if perfil is None or perfil.personal_id is None:
        raise ErrorAplicacion(
            title="Acceso denegado",
            detail="No se encontró registro de personal activo para el auxiliar autenticado.",
            status_code=403,
            error_type="urn:portal:error:asistencia:auxiliar-sin-personal",
        )

    if not institucion.auxiliar_asignado_a_seccion(perfil.personal_id, seccion_uuid):
        raise ErrorAplicacion(
            title="Acceso denegado",
            detail="No tienes permiso para operar sobre una sección que no te fue asignada.",
            status_code=403,
            error_type="urn:portal:error:asistencia:seccion-no-asignada",
        )

    return AuxiliarEnSeccion(actor=actor, personal_id=perfil.personal_id, seccion_id=seccion_uuid)
