"""Dependencias de FastAPI del módulo de evaluación (RF04, RF05–RF08, ADR-003, ADR-004, ADR-008)."""

import uuid
from collections.abc import Callable
from dataclasses import dataclass

from fastapi import Depends
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.core.cola_tareas import obtener_cola_tareas
from app.core.database import obtener_sesion_bd
from app.core.directorio import obtener_directorio
from app.core.errores import ErrorAplicacion
from app.modules.auditoria.dependencies import obtener_servicio_auditoria
from app.modules.auditoria.service import ServicioAuditoria
from app.modules.identidad.dependencies import exigir_roles
from app.modules.identidad.service import UsuarioAutenticado
from app.modules.institucion.dependencies import obtener_servicio_institucion
from app.modules.institucion.service import ServicioInstitucion
from app.modules.matriculas.dependencies import obtener_servicio_matriculas
from app.modules.matriculas.service import ServicioMatriculas

from .exceptions import EvaluacionError
from .repository import RepositorioEvaluacionBD
from .service import ServicioEvaluacion

_exigir_docente = exigir_roles("docente")


@dataclass(frozen=True)
class DocenteEnSeccion:
    """Contexto validado de un docente asignado a una sección (titular, suplente o tutor)."""

    actor: UsuarioAutenticado
    personal_id: uuid.UUID
    seccion_id: uuid.UUID


def error_http(error: EvaluacionError) -> ErrorAplicacion:
    """Traduce una excepción de dominio de evaluación a Problem Details (RFC 9457)."""
    return ErrorAplicacion(
        title=error.titulo,
        detail=str(error),
        status_code=error.estado_http,
        error_type=error.tipo,
    )


def obtener_servicio_evaluacion(
    sesion: Session = Depends(obtener_sesion_bd),
    institucion: ServicioInstitucion = Depends(obtener_servicio_institucion),
    matriculas: ServicioMatriculas = Depends(obtener_servicio_matriculas),
    auditoria: ServicioAuditoria = Depends(obtener_servicio_auditoria),
) -> ServicioEvaluacion:
    """Construye ServicioEvaluacion compartiendo la sesión transaccional de la petición."""
    return ServicioEvaluacion(
        RepositorioEvaluacionBD(sesion),
        institucion=institucion,
        matriculas=matriculas,
        auditoria=auditoria,
        cola_tareas=obtener_cola_tareas(),
        sesion=sesion,
        directorio=obtener_directorio(),
    )


def registrar_post_commit(sesion: Session) -> Callable[[Callable[[], None]], None]:
    """Registra callbacks a ejecutar únicamente después de confirmar el commit de la sesión (ADR-003)."""
    pendientes: list[Callable[[], None]] = []

    def _al_confirmar(_sesion: Session) -> None:
        while pendientes:
            cb = pendientes.pop(0)
            cb()

    def _al_revertir(_sesion: Session) -> None:
        pendientes.clear()

    event.listen(sesion, "after_commit", _al_confirmar)
    event.listen(sesion, "after_rollback", _al_revertir)

    def _encolar(cb: Callable[[], None]) -> None:
        pendientes.append(cb)

    return _encolar


def exigir_docente_de_seccion(
    seccion_id: str,
    actor: UsuarioAutenticado = Depends(_exigir_docente),
    sesion: Session = Depends(obtener_sesion_bd),
    institucion: ServicioInstitucion = Depends(obtener_servicio_institucion),
) -> DocenteEnSeccion:
    """Verifica rol Docente y asignación (titular, suplente o tutor) a la sección (RF04, AC04)."""
    try:
        seccion_uuid = uuid.UUID(seccion_id.strip())
    except ValueError as err:
        raise ErrorAplicacion(
            title="Acceso denegado",
            detail="La sección solicitada no está asignada a este docente.",
            status_code=403,
            error_type="urn:portal:error:evaluacion:seccion-no-asignada",
        ) from err

    perfil = obtener_directorio().perfil_de_usuario(sesion, actor.id)
    if perfil is None or perfil.personal_id is None:
        raise ErrorAplicacion(
            title="Acceso denegado",
            detail="No se encontró registro de personal docente para el usuario autenticado.",
            status_code=403,
            error_type="urn:portal:error:evaluacion:docente-sin-personal",
        )

    if not institucion.docente_asignado_a_seccion(perfil.personal_id, seccion_uuid):
        raise ErrorAplicacion(
            title="Acceso denegado",
            detail="No tienes permiso para acceder o evaluar una sección que no tienes asignada.",
            status_code=403,
            error_type="urn:portal:error:evaluacion:seccion-no-asignada",
        )

    return DocenteEnSeccion(actor=actor, personal_id=perfil.personal_id, seccion_id=seccion_uuid)


def obtener_personal_docente(
    actor: UsuarioAutenticado = Depends(_exigir_docente),
    sesion: Session = Depends(obtener_sesion_bd),
) -> tuple[UsuarioAutenticado, uuid.UUID]:
    """Resuelve el `personal_id` del docente autenticado."""
    perfil = obtener_directorio().perfil_de_usuario(sesion, actor.id)
    if perfil is None or perfil.personal_id is None:
        raise ErrorAplicacion(
            title="Acceso denegado",
            detail="No se encontró registro de personal docente para el usuario autenticado.",
            status_code=403,
        )
    return actor, perfil.personal_id
