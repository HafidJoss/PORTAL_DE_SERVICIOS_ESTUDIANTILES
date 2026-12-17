"""Dependencias de FastAPI del módulo de matrículas (RF18, RF21, HU13, ADR-008)."""

from collections.abc import Callable

from fastapi import Depends
from sqlalchemy.orm import Session

from app.core.database import obtener_sesion_bd
from app.core.directorio import obtener_directorio
from app.core.errores import ErrorAplicacion
from app.modules.auditoria.dependencies import obtener_servicio_auditoria
from app.modules.identidad.dependencies import obtener_servicio_identidad
from app.modules.identidad.service import UsuarioAutenticado
from app.modules.institucion.exceptions import InstitucionError
from app.modules.personas.exceptions import PersonasError
from app.modules.personas.service import crear_servicio_personas_lectura

from .exceptions import MatriculasError
from .repository import RepositorioMatriculasBD
from .service import ServicioMatriculas

ErrorDominioMatriculas = MatriculasError | InstitucionError | PersonasError


def error_http(error: ErrorDominioMatriculas) -> ErrorAplicacion:
    """Traduce excepciones de dominio de matrículas y colaboradores a Problem Details."""
    return ErrorAplicacion(
        title=error.titulo,
        detail=str(error),
        status_code=error.estado_http,
        error_type=error.tipo,
    )


def _resolver_nombre_actor(sesion: Session) -> Callable[[UsuarioAutenticado], str]:
    def _resolver(actor: UsuarioAutenticado) -> str:
        try:
            perfil = obtener_directorio().perfil_de_usuario(sesion, actor.id)
        except RuntimeError:
            return actor.documento
        if perfil is None:
            return actor.documento
        return f"{perfil.nombres} {perfil.apellidos}".strip() or actor.documento

    return _resolver


def obtener_servicio_matriculas(
    sesion: Session = Depends(obtener_sesion_bd),
) -> ServicioMatriculas:
    """Construye `ServicioMatriculas` ligado a la sesión transaccional de la petición."""
    from app.modules.institucion.dependencies import obtener_servicio_institucion

    return ServicioMatriculas(
        repositorio=RepositorioMatriculasBD(sesion),
        institucion=obtener_servicio_institucion(sesion),
        personas=crear_servicio_personas_lectura(sesion, identidad=obtener_servicio_identidad(sesion)),
        auditoria=obtener_servicio_auditoria(sesion),
        resolver_nombre_actor=_resolver_nombre_actor(sesion),
    )
