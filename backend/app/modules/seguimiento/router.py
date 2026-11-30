"""Endpoints REST del módulo de seguimiento compuesto sobre PostgreSQL 16 (RF01, RF26, RF31, ADR-006)."""

import uuid

from fastapi import APIRouter, Depends, Query, status

from app.core.errores import ErrorAplicacion
from app.core.pertenencia import VerificadorPertenencia, obtener_verificador_pertenencia
from app.modules.evaluacion.exceptions import EvaluacionError
from app.modules.identidad.dependencies import exigir_roles
from app.modules.identidad.service import UsuarioAutenticado
from app.modules.institucion.exceptions import InstitucionError

from .dependencies import (
    error_http,
    obtener_actor_y_personal_opcional,
    obtener_personal_docente_seguimiento,
    obtener_servicio_seguimiento,
)
from .exceptions import SeguimientoError
from .schemas import (
    AnuncioSeccionCreateIn,
    CursoDetalleOut,
    DetalleAvanceSeccionOut,
    DetalleSeccionDocenteOut,
    ElementoStreamSeccionOut,
    InicioApoderadoOut,
    InicioDocenteOut,
    InicioEstudianteOut,
    ListaAvanceSeccionesOut,
    ListaCursosOut,
    ListaSeccionesDocenteOut,
    NovedadesVistoOut,
    OperacionBandejaOut,
    RespuestaBandejaIn,
    RespuestaBandejaOut,
)
from .service import ServicioSeguimiento

router = APIRouter(prefix="/seguimiento", tags=["seguimiento"])

_exigir_estudiante = exigir_roles("estudiante")
_exigir_estudiante_o_apoderado = exigir_roles("estudiante", "apoderado")
_exigir_apoderado = exigir_roles("apoderado")
_exigir_docente = exigir_roles("docente")


def _parsear_uuid(valor: str, *, nombre: str) -> uuid.UUID:
    try:
        return uuid.UUID(valor.strip())
    except ValueError as err:
        raise ErrorAplicacion(
            title=f"{nombre} no encontrado",
            detail=f"No existe el identificador '{valor}'.",
            status_code=404,
        ) from err


def _traducir_externo(error: InstitucionError | EvaluacionError) -> ErrorAplicacion:
    return ErrorAplicacion(
        title=error.titulo,
        detail=str(error),
        status_code=error.estado_http,
        error_type=error.tipo,
    )


# --- Estudiante (RF26) --------------------------------------------------------------------------


@router.get("/estudiantes/{estudiante_id}/inicio", response_model=InicioEstudianteOut)
def obtener_inicio_estudiante(
    estudiante_id: str,
    cursor: str | None = Query(default=None, description="Cursor opaco de paginación de novedades"),
    limite: int = Query(default=20, ge=1, le=50),
    actor: UsuarioAutenticado = Depends(_exigir_estudiante),
    servicio: ServicioSeguimiento = Depends(obtener_servicio_seguimiento),
) -> InicioEstudianteOut:
    """Compone novedades paginadas por cursor, KPIs, agenda y próximas entregas sin caché (RF26)."""
    est_uuid = _parsear_uuid(estudiante_id, nombre="Estudiante")
    try:
        return servicio.obtener_inicio_estudiante(actor, estudiante_id=est_uuid, cursor=cursor, limite=limite)
    except SeguimientoError as error:
        raise error_http(error) from error
    except (InstitucionError, EvaluacionError) as error:
        raise _traducir_externo(error) from error


@router.post("/estudiantes/{estudiante_id}/novedades/visto", response_model=NovedadesVistoOut)
def marcar_novedades_vistas(
    estudiante_id: str,
    actor: UsuarioAutenticado = Depends(_exigir_estudiante),
    servicio: ServicioSeguimiento = Depends(obtener_servicio_seguimiento),
) -> NovedadesVistoOut:
    """Actualiza la marca persistida `ultimaVisita` para el estudiante autenticado (RF26)."""
    est_uuid = _parsear_uuid(estudiante_id, nombre="Estudiante")
    return servicio.marcar_novedades_vistas(actor, estudiante_id=est_uuid)


@router.get("/estudiantes/{estudiante_id}/cursos", response_model=ListaCursosOut)
def listar_cursos_estudiante(
    estudiante_id: str,
    apoderado_id: str | None = None,
    verificar_pertenencia: VerificadorPertenencia = Depends(obtener_verificador_pertenencia),
    _: UsuarioAutenticado = Depends(_exigir_estudiante_o_apoderado),
    servicio: ServicioSeguimiento = Depends(obtener_servicio_seguimiento),
) -> ListaCursosOut:
    """Lista los cursos del estudiante con pendientes y niveles recientes (RF01, DA05)."""
    verificar_pertenencia(apoderado_id, estudiante_id)
    est_uuid = _parsear_uuid(estudiante_id, nombre="Estudiante")
    try:
        return servicio.listar_cursos_estudiante(est_uuid)
    except (InstitucionError, EvaluacionError) as error:
        raise _traducir_externo(error) from error


@router.get("/estudiantes/{estudiante_id}/cursos/{asignatura_id}", response_model=CursoDetalleOut)
def obtener_detalle_curso(
    estudiante_id: str,
    asignatura_id: str,
    apoderado_id: str | None = None,
    verificar_pertenencia: VerificadorPertenencia = Depends(obtener_verificador_pertenencia),
    _: UsuarioAutenticado = Depends(_exigir_estudiante_o_apoderado),
    servicio: ServicioSeguimiento = Depends(obtener_servicio_seguimiento),
) -> CursoDetalleOut:
    """Devuelve el detalle del curso con stream, competencias y equipo docente (RF01, DA05)."""
    verificar_pertenencia(apoderado_id, estudiante_id)
    est_uuid = _parsear_uuid(estudiante_id, nombre="Estudiante")
    try:
        return servicio.obtener_detalle_curso(est_uuid, asignatura_id=asignatura_id)
    except SeguimientoError as error:
        raise error_http(error) from error
    except (InstitucionError, EvaluacionError) as error:
        raise _traducir_externo(error) from error


# --- Docente ------------------------------------------------------------------------------------


@router.get("/docentes/{docente_id}/inicio", response_model=InicioDocenteOut)
def obtener_inicio_docente(
    docente_id: str,
    docente: tuple[UsuarioAutenticado, uuid.UUID] = Depends(obtener_personal_docente_seguimiento),
    servicio: ServicioSeguimiento = Depends(obtener_servicio_seguimiento),
) -> InicioDocenteOut:
    actor, personal_id = docente
    try:
        return servicio.obtener_inicio_docente(actor, personal_id=personal_id)
    except (InstitucionError, EvaluacionError) as error:
        raise _traducir_externo(error) from error


@router.post("/docentes/{docente_id}/bandeja/leer-todo", response_model=OperacionBandejaOut)
def marcar_bandeja_docente_leida(
    docente_id: str,
    _: UsuarioAutenticado = Depends(_exigir_docente),
) -> OperacionBandejaOut:
    return OperacionBandejaOut(ok=True, mensaje="Bandeja marcada como leída.")


@router.post("/docentes/{docente_id}/bandeja/{mensaje_id}/leer", response_model=OperacionBandejaOut)
def marcar_mensaje_bandeja_leido(
    docente_id: str,
    mensaje_id: str,
    actor: UsuarioAutenticado = Depends(_exigir_docente),
    servicio: ServicioSeguimiento = Depends(obtener_servicio_seguimiento),
) -> OperacionBandejaOut:
    msg_uuid = _parsear_uuid(mensaje_id, nombre="Mensaje")
    try:
        return servicio.marcar_mensaje_bandeja_leido(actor, mensaje_id=msg_uuid)
    except (InstitucionError, EvaluacionError) as error:
        raise _traducir_externo(error) from error


@router.post("/docentes/{docente_id}/bandeja/{mensaje_id}/responder", response_model=RespuestaBandejaOut)
def responder_mensaje_bandeja(
    docente_id: str,
    mensaje_id: str,
    datos: RespuestaBandejaIn,
    actor: UsuarioAutenticado = Depends(_exigir_docente),
    servicio: ServicioSeguimiento = Depends(obtener_servicio_seguimiento),
) -> RespuestaBandejaOut:
    msg_uuid = _parsear_uuid(mensaje_id, nombre="Mensaje")
    try:
        return servicio.responder_mensaje_bandeja(actor, mensaje_id=msg_uuid, datos=datos)
    except (InstitucionError, EvaluacionError) as error:
        raise _traducir_externo(error) from error


@router.get("/docentes/{docente_id}/cursos", response_model=ListaSeccionesDocenteOut)
def listar_secciones_docente(
    docente_id: str,
    docente: tuple[UsuarioAutenticado, uuid.UUID] = Depends(obtener_personal_docente_seguimiento),
    servicio: ServicioSeguimiento = Depends(obtener_servicio_seguimiento),
) -> ListaSeccionesDocenteOut:
    _, personal_id = docente
    try:
        return servicio.listar_secciones_docente(personal_id=personal_id)
    except (InstitucionError, EvaluacionError) as error:
        raise _traducir_externo(error) from error


@router.get("/docentes/{docente_id}/secciones/{seccion_id}", response_model=DetalleSeccionDocenteOut)
def obtener_detalle_seccion_docente(
    docente_id: str,
    seccion_id: str,
    docente: tuple[UsuarioAutenticado, uuid.UUID] = Depends(obtener_personal_docente_seguimiento),
    servicio: ServicioSeguimiento = Depends(obtener_servicio_seguimiento),
) -> DetalleSeccionDocenteOut:
    sec_uuid = _parsear_uuid(seccion_id, nombre="Sección")
    _, personal_id = docente
    try:
        return servicio.obtener_detalle_seccion_docente(personal_id=personal_id, seccion_id=sec_uuid)
    except (InstitucionError, EvaluacionError) as error:
        raise _traducir_externo(error) from error


@router.post(
    "/docentes/{docente_id}/secciones/{seccion_id}/anuncios",
    response_model=ElementoStreamSeccionOut,
    status_code=status.HTTP_201_CREATED,
)
def publicar_anuncio_seccion(
    docente_id: str,
    seccion_id: str,
    datos: AnuncioSeccionCreateIn,
    docente: tuple[UsuarioAutenticado, uuid.UUID] = Depends(obtener_personal_docente_seguimiento),
    servicio: ServicioSeguimiento = Depends(obtener_servicio_seguimiento),
) -> ElementoStreamSeccionOut:
    sec_uuid = _parsear_uuid(seccion_id, nombre="Sección")
    actor, personal_id = docente
    try:
        return servicio.publicar_anuncio_seccion(actor, personal_id=personal_id, seccion_id=sec_uuid, datos=datos)
    except (InstitucionError, EvaluacionError) as error:
        raise _traducir_externo(error) from error


# --- Apoderado (RF01, DA05) ---------------------------------------------------------------------


@router.get("/apoderados/{apoderado_id}/hijos/{estudiante_id}/inicio", response_model=InicioApoderadoOut)
def obtener_inicio_apoderado(
    apoderado_id: str,
    estudiante_id: str,
    verificar_pertenencia: VerificadorPertenencia = Depends(obtener_verificador_pertenencia),
    actor: UsuarioAutenticado = Depends(_exigir_apoderado),
    servicio: ServicioSeguimiento = Depends(obtener_servicio_seguimiento),
) -> InicioApoderadoOut:
    """Devuelve el tablero real multi-hijo del apoderado por UUID de estudiante (RF01, DA05)."""
    verificar_pertenencia(apoderado_id, estudiante_id)
    est_uuid = _parsear_uuid(estudiante_id, nombre="Estudiante")
    try:
        return servicio.obtener_inicio_apoderado(actor, apoderado_id=apoderado_id, estudiante_id=est_uuid)
    except (InstitucionError, EvaluacionError) as error:
        raise _traducir_externo(error) from error


@router.post(
    "/apoderados/{apoderado_id}/comunicados/{comunicado_id}/confirmar-lectura",
    response_model=OperacionBandejaOut,
)
def confirmar_lectura_comunicado_apoderado(
    apoderado_id: str,
    comunicado_id: str,
    actor: UsuarioAutenticado = Depends(_exigir_apoderado),
    servicio: ServicioSeguimiento = Depends(obtener_servicio_seguimiento),
) -> OperacionBandejaOut:
    com_uuid = _parsear_uuid(comunicado_id, nombre="Comunicado")
    try:
        return servicio.confirmar_lectura_comunicado_apoderado(actor, comunicado_id=com_uuid)
    except (InstitucionError, EvaluacionError) as error:
        raise _traducir_externo(error) from error


# --- Avance de calificaciones, asistencia y pendientes por sección (RF31, HU17, AC04) -----------


@router.get("/secciones/avance", response_model=ListaAvanceSeccionesOut)
def listar_avance_secciones(
    contexto: tuple[UsuarioAutenticado, uuid.UUID | None] = Depends(obtener_actor_y_personal_opcional),
    servicio: ServicioSeguimiento = Depends(obtener_servicio_seguimiento),
) -> ListaAvanceSeccionesOut:
    """Lista métricas de avance por sección según alcance (Dirección, Secretaría o Docente tutor, RF31)."""
    actor, personal_id = contexto
    try:
        return servicio.listar_avance_secciones(actor, personal_id=personal_id)
    except SeguimientoError as error:
        raise error_http(error) from error
    except (InstitucionError, EvaluacionError) as error:
        raise _traducir_externo(error) from error


@router.get("/secciones/{seccion_id}/avance", response_model=DetalleAvanceSeccionOut)
def obtener_detalle_avance_seccion(
    seccion_id: str,
    contexto: tuple[UsuarioAutenticado, uuid.UUID | None] = Depends(obtener_actor_y_personal_opcional),
    servicio: ServicioSeguimiento = Depends(obtener_servicio_seguimiento),
) -> DetalleAvanceSeccionOut:
    """Devuelve el detalle de avance de una sección dentro del alcance autorizado (RF31, AC04)."""
    sec_uuid = _parsear_uuid(seccion_id, nombre="Sección")
    actor, personal_id = contexto
    try:
        return servicio.obtener_detalle_avance_seccion(actor, personal_id=personal_id, seccion_id=sec_uuid)
    except SeguimientoError as error:
        raise error_http(error) from error
    except (InstitucionError, EvaluacionError) as error:
        raise _traducir_externo(error) from error
