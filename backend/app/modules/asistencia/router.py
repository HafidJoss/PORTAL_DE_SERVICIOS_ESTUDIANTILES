"""Endpoints REST del módulo de asistencia sobre PostgreSQL 16 (RF19, RF20, DA05, ADR-008)."""

import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query, Request, status

from app.core.errores import ErrorAplicacion
from app.core.pertenencia import VerificadorPertenencia, obtener_verificador_pertenencia
from app.modules.identidad.dependencies import exigir_roles, ip_cliente
from app.modules.identidad.service import UsuarioAutenticado
from app.modules.institucion.exceptions import InstitucionError

from .dependencies import (
    AuxiliarEnSeccion,
    error_http,
    exigir_auxiliar_de_seccion,
    obtener_servicio_asistencia,
)
from .exceptions import AsistenciaError
from .schemas import (
    AsistenciaDiariaSeccionOut,
    AsistenciaMesOut,
    JustificacionAuxiliarOut,
    JustificacionCreateIn,
    JustificacionOut,
    ListaJustificacionesSeccionOut,
    RegistroDiarioMasivoIn,
    ResolverJustificacionIn,
)
from .service import ServicioAsistencia

router = APIRouter(prefix="/asistencia", tags=["asistencia"])

_exigir_estudiante_o_apoderado = exigir_roles("estudiante", "apoderado")
_exigir_apoderado = exigir_roles("apoderado")


def _parsear_uuid(valor: str, *, nombre: str) -> uuid.UUID:
    try:
        return uuid.UUID(valor.strip())
    except ValueError as err:
        raise ErrorAplicacion(
            title=f"{nombre} no encontrado",
            detail=f"No existe el identificador '{valor}'.",
            status_code=404,
        ) from err


@router.get("/estudiantes/{estudiante_id}", response_model=AsistenciaMesOut)
def obtener_asistencia_mensual(
    estudiante_id: str,
    mes: int = Query(default=11, ge=1, le=12),
    anio: int = Query(default=2026, ge=2020, le=2100),
    apoderado_id: str | None = None,
    verificar_pertenencia: VerificadorPertenencia = Depends(obtener_verificador_pertenencia),
    _: UsuarioAutenticado = Depends(_exigir_estudiante_o_apoderado),
    servicio: ServicioAsistencia = Depends(obtener_servicio_asistencia),
) -> AsistenciaMesOut:
    """Devuelve KPIs, calendario mensual e incidencias de asistencia (RF20, DA05)."""
    verificar_pertenencia(apoderado_id, estudiante_id)
    est_uuid = _parsear_uuid(estudiante_id, nombre="Estudiante")
    try:
        return servicio.obtener_asistencia_mensual(est_uuid, mes=mes, anio=anio)
    except AsistenciaError as error:
        raise error_http(error) from error


@router.post(
    "/apoderados/{apoderado_id}/hijos/{estudiante_id}/justificaciones",
    response_model=JustificacionOut,
    status_code=status.HTTP_201_CREATED,
)
def enviar_justificacion_asistencia(
    apoderado_id: str,
    estudiante_id: str,
    datos: JustificacionCreateIn,
    verificar_pertenencia: VerificadorPertenencia = Depends(obtener_verificador_pertenencia),
    actor: UsuarioAutenticado = Depends(_exigir_apoderado),
    servicio: ServicioAsistencia = Depends(obtener_servicio_asistencia),
) -> JustificacionOut:
    """Registra una justificación escrita enviada por el apoderado al auxiliar (RF20, RC08, DA05)."""
    verificar_pertenencia(apoderado_id, estudiante_id)
    est_uuid = _parsear_uuid(estudiante_id, nombre="Estudiante")
    try:
        return servicio.enviar_justificacion(actor, estudiante_id=est_uuid, datos=datos)
    except AsistenciaError as error:
        raise error_http(error) from error


@router.get("/secciones/{seccion_id}/diaria", response_model=AsistenciaDiariaSeccionOut)
def consultar_asistencia_diaria(
    fecha: date = Query(..., description="Fecha de consulta en formato YYYY-MM-DD"),
    contexto: AuxiliarEnSeccion = Depends(exigir_auxiliar_de_seccion),
    servicio: ServicioAsistencia = Depends(obtener_servicio_asistencia),
) -> AsistenciaDiariaSeccionOut:
    """Consulta la nómina diaria de una sección asignada al Auxiliar (RF19, AC04)."""
    try:
        return servicio.consultar_asistencia_diaria(seccion_id=contexto.seccion_id, fecha=fecha)
    except AsistenciaError as error:
        raise error_http(error) from error
    except InstitucionError as error:
        raise ErrorAplicacion(title=error.titulo, detail=str(error), status_code=error.estado_http) from error


@router.put("/secciones/{seccion_id}/diaria", response_model=AsistenciaDiariaSeccionOut)
def registrar_asistencia_diaria(
    datos: RegistroDiarioMasivoIn,
    contexto: AuxiliarEnSeccion = Depends(exigir_auxiliar_de_seccion),
    servicio: ServicioAsistencia = Depends(obtener_servicio_asistencia),
) -> AsistenciaDiariaSeccionOut:
    """Registra o actualiza idempotentemente la asistencia masiva del día (RF19, AC07)."""
    try:
        return servicio.registrar_asistencia_diaria(
            seccion_id=contexto.seccion_id,
            personal_id=contexto.personal_id,
            datos=datos,
        )
    except AsistenciaError as error:
        raise error_http(error) from error
    except InstitucionError as error:
        raise ErrorAplicacion(title=error.titulo, detail=str(error), status_code=error.estado_http) from error


@router.get("/secciones/{seccion_id}/justificaciones", response_model=ListaJustificacionesSeccionOut)
def listar_justificaciones_seccion(
    contexto: AuxiliarEnSeccion = Depends(exigir_auxiliar_de_seccion),
    servicio: ServicioAsistencia = Depends(obtener_servicio_asistencia),
) -> ListaJustificacionesSeccionOut:
    """Lista las solicitudes de justificación de una sección asignada al Auxiliar (RF19, RF20)."""
    try:
        return servicio.listar_justificaciones_seccion(seccion_id=contexto.seccion_id)
    except AsistenciaError as error:
        raise error_http(error) from error


@router.post(
    "/secciones/{seccion_id}/justificaciones/{justificacion_id}/resolver",
    response_model=JustificacionAuxiliarOut,
)
def resolver_justificacion_seccion(
    justificacion_id: str,
    datos: ResolverJustificacionIn,
    request: Request,
    contexto: AuxiliarEnSeccion = Depends(exigir_auxiliar_de_seccion),
    servicio: ServicioAsistencia = Depends(obtener_servicio_asistencia),
) -> JustificacionAuxiliarOut:
    """Aprueba o rechaza una justificación escrita registrando auditoría atómica (RF19, RF18)."""
    just_uuid = _parsear_uuid(justificacion_id, nombre="Justificación")
    try:
        return servicio.resolver_justificacion(
            contexto.actor,
            seccion_id=contexto.seccion_id,
            justificacion_id=just_uuid,
            datos=datos,
            ip=ip_cliente(request),
        )
    except AsistenciaError as error:
        raise error_http(error) from error
