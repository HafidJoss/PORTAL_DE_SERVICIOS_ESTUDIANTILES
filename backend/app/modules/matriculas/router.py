"""Endpoints de matrículas y nómina escolar sobre PostgreSQL (RF18, RF21, HU13, AC04)."""

import uuid

from fastapi import APIRouter, Depends, Request

from app.modules.identidad.dependencies import exigir_roles, ip_cliente
from app.modules.identidad.service import UsuarioAutenticado
from app.modules.institucion.exceptions import InstitucionError
from app.modules.personas.exceptions import PersonasError

from .dependencies import error_http, obtener_servicio_matriculas
from .exceptions import MatriculaNoEncontradaError, MatriculasError
from .schemas import (
    AsignarDesdePoolIn,
    CambiarEstadoEstudianteIn,
    MoverEstudianteIn,
    MoverEstudianteOut,
    NominaSeccionOut,
    PoolSinSeccionOut,
)
from .service import ServicioMatriculas

router = APIRouter(prefix="/matriculas", tags=["matriculas"])

# RF21, AC04: solo Administrador y Secretaría Académica gestionan matrículas y nóminas.
_exigir_gestion_matriculas = exigir_roles("administrador", "secretariaAcademica")


def _uuid(valor: str, *, detalle: str) -> uuid.UUID:
    try:
        return uuid.UUID(valor)
    except ValueError as error:
        raise error_http(MatriculaNoEncontradaError(detalle)) from error


@router.get("/sin-seccion", response_model=PoolSinSeccionOut)
def listar_estudiantes_sin_seccion(
    actor: UsuarioAutenticado = Depends(_exigir_gestion_matriculas),
    servicio: ServicioMatriculas = Depends(obtener_servicio_matriculas),
) -> PoolSinSeccionOut:
    """Devuelve los estudiantes de la nómina vigente pendientes de asignación a una sección."""
    try:
        return servicio.listar_pool_sin_seccion(actor)
    except (MatriculasError, InstitucionError, PersonasError) as error:
        raise error_http(error) from error


@router.get("/secciones/{seccion_id}/estudiantes", response_model=NominaSeccionOut)
def listar_estudiantes_seccion(
    seccion_id: str,
    actor: UsuarioAutenticado = Depends(_exigir_gestion_matriculas),
    servicio: ServicioMatriculas = Depends(obtener_servicio_matriculas),
) -> NominaSeccionOut:
    """Devuelve la nómina ordenada alfabéticamente de una sección y sus destinos de traslado."""
    seccion_uuid = _uuid(seccion_id, detalle=f"No existe una sección con identificador '{seccion_id}'.")
    try:
        return servicio.listar_nomina_seccion(actor, seccion_uuid)
    except (MatriculasError, InstitucionError, PersonasError) as error:
        raise error_http(error) from error


@router.post("/asignar", response_model=NominaSeccionOut)
def asignar_estudiante_desde_pool(
    datos: AsignarDesdePoolIn,
    request: Request,
    actor: UsuarioAutenticado = Depends(_exigir_gestion_matriculas),
    servicio: ServicioMatriculas = Depends(obtener_servicio_matriculas),
) -> NominaSeccionOut:
    """Asigna un estudiante del pool Sin sección a una sección del grado correspondiente."""
    estudiante_uuid = _uuid(
        datos.estudiante_id,
        detalle=f"No se encontró al estudiante '{datos.estudiante_id}' en el pool sin sección.",
    )
    seccion_uuid = _uuid(
        datos.seccion_id,
        detalle=f"No existe una sección con identificador '{datos.seccion_id}'.",
    )
    try:
        return servicio.asignar_desde_pool(
            actor,
            estudiante_id=estudiante_uuid,
            seccion_id=seccion_uuid,
            ip=ip_cliente(request),
        )
    except (MatriculasError, InstitucionError, PersonasError) as error:
        raise error_http(error) from error


@router.patch("/estudiantes/{estudiante_id}/mover", response_model=MoverEstudianteOut)
def mover_estudiante_seccion(
    estudiante_id: str,
    datos: MoverEstudianteIn,
    request: Request,
    actor: UsuarioAutenticado = Depends(_exigir_gestion_matriculas),
    servicio: ServicioMatriculas = Depends(obtener_servicio_matriculas),
) -> MoverEstudianteOut:
    """Mueve a un estudiante a otra sección del mismo grado o lo retira al pool ('__pool')."""
    estudiante_uuid = _uuid(
        estudiante_id,
        detalle=f"No se encontró al estudiante '{estudiante_id}'.",
    )
    origen_uuid = _uuid(
        datos.seccion_origen_id,
        detalle=f"No existe la sección '{datos.seccion_origen_id}'.",
    )
    try:
        return servicio.mover_estudiante(
            actor,
            estudiante_id=estudiante_uuid,
            seccion_origen_id=origen_uuid,
            seccion_destino_id=datos.seccion_destino_id,
            ip=ip_cliente(request),
        )
    except (MatriculasError, InstitucionError, PersonasError) as error:
        raise error_http(error) from error


@router.patch("/estudiantes/{estudiante_id}/estado", response_model=NominaSeccionOut)
def cambiar_estado_estudiante(
    estudiante_id: str,
    datos: CambiarEstadoEstudianteIn,
    request: Request,
    actor: UsuarioAutenticado = Depends(_exigir_gestion_matriculas),
    servicio: ServicioMatriculas = Depends(obtener_servicio_matriculas),
) -> NominaSeccionOut:
    """Actualiza el estado (Activo, Retirado, Trasladado) de un estudiante en su sección."""
    estudiante_uuid = _uuid(
        estudiante_id,
        detalle=f"No se encontró al estudiante '{estudiante_id}'.",
    )
    seccion_uuid = _uuid(
        datos.seccion_id,
        detalle=f"No existe la sección '{datos.seccion_id}'.",
    )
    try:
        return servicio.cambiar_estado(
            actor,
            estudiante_id=estudiante_uuid,
            seccion_id=seccion_uuid,
            estado=datos.estado,
            ip=ip_cliente(request),
        )
    except (MatriculasError, InstitucionError, PersonasError) as error:
        raise error_http(error) from error
