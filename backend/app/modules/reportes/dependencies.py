"""Dependencias de FastAPI del módulo de reportes y worker interno OIDC (ADR-002, ADR-003, ADR-008)."""

import uuid

from fastapi import Depends, Header
from sqlalchemy.orm import Session

from app.core.database import obtener_sesion_bd
from app.core.directorio import obtener_directorio
from app.core.errores import ErrorAplicacion
from app.core.ocupacion import obtener_contexto_escolar
from app.core.storage import obtener_almacenamiento
from app.core.tareas import ErrorAutenticacionTarea, verificar_token_tarea_interna
from app.modules.evaluacion.dependencies import obtener_servicio_evaluacion
from app.modules.evaluacion.service import ServicioEvaluacion
from app.modules.identidad.dependencies import exigir_roles
from app.modules.identidad.service import UsuarioAutenticado
from app.modules.institucion.dependencies import obtener_servicio_institucion
from app.modules.institucion.service import ServicioInstitucion
from app.modules.matriculas.dependencies import obtener_servicio_matriculas
from app.modules.matriculas.service import ServicioMatriculas

from .exceptions import ReportesError
from .repository import RepositorioReportesBD
from .service import ServicioReportes

_exigir_docente = exigir_roles("docente")


def error_http(error: ReportesError) -> ErrorAplicacion:
    """Traduce una excepción de dominio de reportes a Problem Details (RFC 9457)."""
    return ErrorAplicacion(
        title=error.titulo,
        detail=str(error),
        status_code=error.estado_http,
        error_type=error.tipo,
    )


def obtener_servicio_reportes(
    sesion: Session = Depends(obtener_sesion_bd),
    institucion: ServicioInstitucion = Depends(obtener_servicio_institucion),
    matriculas: ServicioMatriculas = Depends(obtener_servicio_matriculas),
    evaluacion: ServicioEvaluacion = Depends(obtener_servicio_evaluacion),
) -> ServicioReportes:
    """Construye ServicioReportes con la sesión transaccional y el adaptador de storage."""
    return ServicioReportes(
        RepositorioReportesBD(sesion),
        institucion=institucion,
        matriculas=matriculas,
        evaluacion=evaluacion,
        storage=obtener_almacenamiento(),
        contexto_escolar=obtener_contexto_escolar(),
        sesion=sesion,
    )


def obtener_personal_docente_reportes(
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


def exigir_worker_interno(authorization: str | None = Header(default=None)) -> dict:
    """Protege el worker interno `/api/v1/internal/tareas/...` con token OIDC o secreto local (ADR-003)."""
    try:
        return verificar_token_tarea_interna(authorization)
    except ErrorAutenticacionTarea as err:
        raise ErrorAplicacion(
            title="Worker no autorizado",
            detail=str(err),
            status_code=401,
            error_type="urn:portal:error:tareas:no-autorizado",
        ) from err
