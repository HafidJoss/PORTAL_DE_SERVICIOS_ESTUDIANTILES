"""Dependencias de FastAPI del módulo de seguimiento (RF01, RF26, RF31, ADR-006, ADR-008)."""

import uuid

from fastapi import Depends
from sqlalchemy.orm import Session

from app.core.database import obtener_sesion_bd
from app.core.directorio import obtener_directorio
from app.core.errores import ErrorAplicacion
from app.core.ocupacion import obtener_contexto_escolar
from app.modules.asistencia.dependencies import obtener_servicio_asistencia
from app.modules.asistencia.service import ServicioAsistencia
from app.modules.evaluacion.dependencies import obtener_servicio_evaluacion
from app.modules.evaluacion.service import ServicioEvaluacion
from app.modules.identidad.dependencies import exigir_roles, obtener_usuario_actual
from app.modules.identidad.service import UsuarioAutenticado
from app.modules.institucion.dependencies import obtener_servicio_institucion
from app.modules.institucion.service import ServicioInstitucion
from app.modules.matriculas.dependencies import obtener_servicio_matriculas
from app.modules.matriculas.service import ServicioMatriculas

from .exceptions import SeguimientoError
from .repository import RepositorioSeguimientoBD
from .service import ServicioSeguimiento

_exigir_docente = exigir_roles("docente")


def error_http(error: SeguimientoError) -> ErrorAplicacion:
    """Traduce una excepción de dominio de seguimiento a Problem Details (RFC 9457)."""
    return ErrorAplicacion(
        title=error.titulo,
        detail=str(error),
        status_code=error.estado_http,
        error_type=error.tipo,
    )


def obtener_servicio_seguimiento(
    sesion: Session = Depends(obtener_sesion_bd),
    institucion: ServicioInstitucion = Depends(obtener_servicio_institucion),
    matriculas: ServicioMatriculas = Depends(obtener_servicio_matriculas),
    evaluacion: ServicioEvaluacion = Depends(obtener_servicio_evaluacion),
    asistencia: ServicioAsistencia = Depends(obtener_servicio_asistencia),
) -> ServicioSeguimiento:
    """Construye ServicioSeguimiento componiendo servicios de módulos inferiores sin caché."""
    return ServicioSeguimiento(
        RepositorioSeguimientoBD(sesion),
        institucion=institucion,
        matriculas=matriculas,
        evaluacion=evaluacion,
        asistencia=asistencia,
        contexto_escolar=obtener_contexto_escolar(),
        sesion=sesion,
    )


def obtener_personal_docente_seguimiento(
    actor: UsuarioAutenticado = Depends(_exigir_docente),
    sesion: Session = Depends(obtener_sesion_bd),
) -> tuple[UsuarioAutenticado, uuid.UUID]:
    perfil = obtener_directorio().perfil_de_usuario(sesion, actor.id)
    if perfil is None or perfil.personal_id is None:
        raise ErrorAplicacion(
            title="Acceso denegado",
            detail="No se encontró registro de personal docente para el usuario autenticado.",
            status_code=403,
        )
    return actor, perfil.personal_id


def obtener_actor_y_personal_opcional(
    actor: UsuarioAutenticado = Depends(obtener_usuario_actual),
    sesion: Session = Depends(obtener_sesion_bd),
) -> tuple[UsuarioAutenticado, uuid.UUID | None]:
    """Resuelve el actor autenticado y su `personal_id` si corresponde (usado en RF31)."""
    if sesion is None:
        return actor, None
    perfil = obtener_directorio().perfil_de_usuario(sesion, actor.id)
    return actor, perfil.personal_id if perfil is not None else None
