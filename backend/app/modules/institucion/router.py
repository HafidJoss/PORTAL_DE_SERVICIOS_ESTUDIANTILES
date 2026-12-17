"""Endpoints del módulo de institución sobre PostgreSQL (RF03–RF05, RF18, RF27, RF30, RF31)."""

import uuid

from fastapi import APIRouter, Body, Depends, Query, Request

from app.modules.identidad.dependencies import exigir_roles, ip_cliente
from app.modules.identidad.service import UsuarioAutenticado

from .dependencies import error_http, obtener_servicio_institucion
from .exceptions import InstitucionError, RecursoInstitucionNoEncontradoError
from .schemas import (
    AnioLectivoCreateIn,
    AsignacionDocenteOut,
    AsignacionDocenteUpdateIn,
    AsignaturaCatalogoOut,
    CatalogoAsignaturasOut,
    EliminacionSeccionOut,
    EstadoAsignaturaIn,
    FechasTrimestreIn,
    ListaAsignacionesOut,
    ListaSeccionesOut,
    ListaTrimestresOut,
    NivelAsignaturas,
    NivelCatalogo,
    PublicarLibretaIn,
    SeccionAdminOut,
    SeccionCreateIn,
    SeccionUpdateIn,
    SolicitudAdminOut,
    TableroAdminOut,
    TransicionTrimestreIn,
    TrimestreAdminOut,
)
from .service import ServicioInstitucion

router = APIRouter(prefix="/institucion", tags=["institucion"])

_exigir_rol_administrador = exigir_roles("administrador")
_exigir_roles_trimestre_direccion = exigir_roles("administrador", "direccion")


def _parsear_uuid(valor: str, descripcion: str) -> uuid.UUID:
    try:
        return uuid.UUID(valor)
    except ValueError as error:
        raise error_http(
            RecursoInstitucionNoEncontradoError(f"No existe {descripcion} con identificador '{valor}'.")
        ) from error


@router.get("/tablero-admin", response_model=TableroAdminOut)
def obtener_tablero_admin(
    actor: UsuarioAutenticado = Depends(_exigir_rol_administrador),
    servicio: ServicioInstitucion = Depends(obtener_servicio_institucion),
) -> TableroAdminOut:
    """Devuelve KPIs, bandeja de solicitudes, trimestre actual y avance por sección."""
    try:
        return servicio.obtener_tablero_admin(actor)
    except InstitucionError as error:
        raise error_http(error) from error


@router.patch("/solicitudes/{solicitud_id}/atender", response_model=SolicitudAdminOut)
def atender_solicitud_admin(
    solicitud_id: str,
    request: Request,
    actor: UsuarioAutenticado = Depends(_exigir_rol_administrador),
    servicio: ServicioInstitucion = Depends(obtener_servicio_institucion),
) -> SolicitudAdminOut:
    """Marca una solicitud operativa como atendida."""
    solicitud_uuid = _parsear_uuid(solicitud_id, "una solicitud operativa")
    try:
        return servicio.atender_solicitud(actor, solicitud_uuid, ip=ip_cliente(request))
    except InstitucionError as error:
        raise error_http(error) from error


@router.get("/trimestres", response_model=ListaTrimestresOut)
def listar_trimestres_admin(
    _: UsuarioAutenticado = Depends(_exigir_rol_administrador),
    servicio: ServicioInstitucion = Depends(obtener_servicio_institucion),
) -> ListaTrimestresOut:
    """Lista los trimestres del año escolar vigente y su estado."""
    try:
        return servicio.listar_trimestres()
    except InstitucionError as error:
        raise error_http(error) from error


@router.post("/anios-lectivos", response_model=ListaTrimestresOut, status_code=201)
def abrir_anio_lectivo(
    datos: AnioLectivoCreateIn,
    request: Request,
    actor: UsuarioAutenticado = Depends(_exigir_rol_administrador),
    servicio: ServicioInstitucion = Depends(obtener_servicio_institucion),
) -> ListaTrimestresOut:
    """Abre el año lectivo con sus tres trimestres Aperturado (RF05, HU09)."""
    try:
        return servicio.abrir_anio_lectivo(actor, datos, ip=ip_cliente(request))
    except InstitucionError as error:
        raise error_http(error) from error


@router.patch("/trimestres/{trimestre_id}/fechas", response_model=TrimestreAdminOut)
def actualizar_fechas_trimestre(
    trimestre_id: int,
    datos: FechasTrimestreIn,
    request: Request,
    actor: UsuarioAutenticado = Depends(_exigir_rol_administrador),
    servicio: ServicioInstitucion = Depends(obtener_servicio_institucion),
) -> TrimestreAdminOut:
    """Corrige las fechas de un trimestre Aperturado con bloqueo optimista (RF05)."""
    try:
        return servicio.actualizar_fechas_trimestre(actor, trimestre_id, datos, ip=ip_cliente(request))
    except InstitucionError as error:
        raise error_http(error) from error


@router.post("/trimestres/{trimestre_id}/transicion", response_model=TrimestreAdminOut)
def ejecutar_transicion_trimestre(
    trimestre_id: int,
    datos: TransicionTrimestreIn,
    request: Request,
    actor: UsuarioAutenticado = Depends(_exigir_roles_trimestre_direccion),
    servicio: ServicioInstitucion = Depends(obtener_servicio_institucion),
) -> TrimestreAdminOut:
    """Avanza o reabre un trimestre aplicando reglas por rol, versión optimista y auditoría."""
    try:
        return servicio.ejecutar_transicion_trimestre(
            actor,
            trimestre_id,
            datos,
            ip=ip_cliente(request),
        )
    except InstitucionError as error:
        raise error_http(error) from error


@router.post("/trimestres/{trimestre_id}/publicar-libreta", response_model=TrimestreAdminOut)
def publicar_libreta_trimestre(
    trimestre_id: int,
    request: Request,
    datos: PublicarLibretaIn | None = Body(default=None),
    actor: UsuarioAutenticado = Depends(_exigir_roles_trimestre_direccion),
    servicio: ServicioInstitucion = Depends(obtener_servicio_institucion),
) -> TrimestreAdminOut:
    """Publica la libreta de un trimestre cerrado y registra auditoría (RF27, RF18)."""
    try:
        return servicio.publicar_libreta_trimestre(
            actor,
            trimestre_id,
            version=datos.version if datos is not None else None,
            ip=ip_cliente(request),
        )
    except InstitucionError as error:
        raise error_http(error) from error


@router.get("/secciones", response_model=ListaSeccionesOut)
def listar_secciones_admin(
    nivel: NivelCatalogo = Query(default="Secundaria"),
    grado: int = Query(default=1, ge=1, le=6),
    _: UsuarioAutenticado = Depends(_exigir_rol_administrador),
    servicio: ServicioInstitucion = Depends(obtener_servicio_institucion),
) -> ListaSeccionesOut:
    """Lista secciones de un nivel y grado, letras libres A–P y opciones de personal."""
    try:
        return servicio.listar_secciones(nivel, grado)
    except InstitucionError as error:
        raise error_http(error) from error


@router.post("/secciones", response_model=SeccionAdminOut, status_code=201)
def crear_seccion_admin(
    datos: SeccionCreateIn,
    request: Request,
    actor: UsuarioAutenticado = Depends(_exigir_rol_administrador),
    servicio: ServicioInstitucion = Depends(obtener_servicio_institucion),
) -> SeccionAdminOut:
    """Crea una nueva sección escolar validando letra disponible A–P (RF03, RF18)."""
    try:
        return servicio.crear_seccion(actor, datos, ip=ip_cliente(request))
    except InstitucionError as error:
        raise error_http(error) from error


@router.patch("/secciones/{seccion_id}", response_model=SeccionAdminOut)
def actualizar_personal_seccion(
    seccion_id: str,
    datos: SeccionUpdateIn,
    request: Request,
    actor: UsuarioAutenticado = Depends(_exigir_rol_administrador),
    servicio: ServicioInstitucion = Depends(obtener_servicio_institucion),
) -> SeccionAdminOut:
    """Actualiza el tutor(a) y/o auxiliar de una sección registrando auditoría."""
    seccion_uuid = _parsear_uuid(seccion_id, "la sección")
    try:
        return servicio.actualizar_seccion(actor, seccion_uuid, datos, ip=ip_cliente(request))
    except InstitucionError as error:
        raise error_http(error) from error


@router.delete("/secciones/{seccion_id}", response_model=EliminacionSeccionOut)
def eliminar_seccion_admin(
    seccion_id: str,
    request: Request,
    actor: UsuarioAutenticado = Depends(_exigir_rol_administrador),
    servicio: ServicioInstitucion = Depends(obtener_servicio_institucion),
) -> EliminacionSeccionOut:
    """Elimina una sección solo si no tiene estudiantes asignados (RF03, RF18)."""
    seccion_uuid = _parsear_uuid(seccion_id, "la sección")
    try:
        return servicio.eliminar_seccion(actor, seccion_uuid, ip=ip_cliente(request))
    except InstitucionError as error:
        raise error_http(error) from error


@router.get("/asignaturas", response_model=CatalogoAsignaturasOut)
def listar_asignaturas_cneb(
    nivel: NivelAsignaturas = Query(default="Secundaria"),
    _: UsuarioAutenticado = Depends(_exigir_rol_administrador),
    servicio: ServicioInstitucion = Depends(obtener_servicio_institucion),
) -> CatalogoAsignaturasOut:
    """Devuelve las asignaturas oficiales y sus competencias CNEB por nivel (RF03)."""
    try:
        return servicio.listar_catalogo_asignaturas(nivel)
    except InstitucionError as error:
        raise error_http(error) from error


@router.patch("/asignaturas/{asignatura_id}/activa", response_model=AsignaturaCatalogoOut)
def cambiar_estado_asignatura(
    asignatura_id: str,
    datos: EstadoAsignaturaIn,
    request: Request,
    actor: UsuarioAutenticado = Depends(_exigir_rol_administrador),
    servicio: ServicioInstitucion = Depends(obtener_servicio_institucion),
) -> AsignaturaCatalogoOut:
    """Activa o desactiva un área del catálogo oficial CNEB (RF03)."""
    try:
        asignatura_uuid = _parsear_uuid(asignatura_id, "área curricular")
        return servicio.cambiar_estado_asignatura(actor, asignatura_uuid, datos, ip=ip_cliente(request))
    except InstitucionError as error:
        raise error_http(error) from error


@router.get("/asignaciones", response_model=ListaAsignacionesOut)
def listar_asignaciones_docentes(
    seccion_id: str = Query(default=""),
    _: UsuarioAutenticado = Depends(_exigir_rol_administrador),
    servicio: ServicioInstitucion = Depends(obtener_servicio_institucion),
) -> ListaAsignacionesOut:
    """Lista la plana docente titular y suplente por asignatura de una sección."""
    seccion_uuid = _parsear_uuid(seccion_id, "la sección")
    try:
        return servicio.listar_asignaciones(seccion_uuid)
    except InstitucionError as error:
        raise error_http(error) from error


@router.patch("/asignaciones", response_model=AsignacionDocenteOut)
def actualizar_asignacion_docente(
    datos: AsignacionDocenteUpdateIn,
    request: Request,
    actor: UsuarioAutenticado = Depends(_exigir_rol_administrador),
    servicio: ServicioInstitucion = Depends(obtener_servicio_institucion),
) -> AsignacionDocenteOut:
    """Actualiza el docente titular y/o suplente de una asignatura y registra auditoría."""
    try:
        return servicio.actualizar_asignacion(actor, datos, ip=ip_cliente(request))
    except InstitucionError as error:
        raise error_http(error) from error
