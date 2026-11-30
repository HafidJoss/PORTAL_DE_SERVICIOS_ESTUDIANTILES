"""Endpoints REST del módulo de reportes y worker interno sobre PostgreSQL 16 (RF15, RF16, RF27–RF30)."""

import uuid

from fastapi import APIRouter, Depends, Request

from app.core.errores import ErrorAplicacion
from app.core.pertenencia import VerificadorPertenencia, obtener_verificador_pertenencia
from app.modules.identidad.dependencies import exigir_roles, ip_cliente
from app.modules.identidad.service import UsuarioAutenticado
from app.modules.institucion.exceptions import InstitucionError

from .dependencies import (
    error_http,
    exigir_worker_interno,
    obtener_personal_docente_reportes,
    obtener_servicio_reportes,
)
from .exceptions import ReportesError
from .schemas import (
    LibretasOut,
    LoteLibretasTareaIn,
    ResultadoLoteLibretasOut,
    ResumenSiagieDocenteOut,
    ResumenSiagieInstitucionalOut,
    SolicitudDescargaSiagieIn,
    UrlDescargaOut,
)
from .service import ServicioReportes

router = APIRouter(prefix="/reportes", tags=["reportes"])
router_interno = APIRouter(prefix="/internal/tareas/reportes", tags=["tareas-internas"])

_exigir_estudiante_o_apoderado = exigir_roles("estudiante", "apoderado")
_exigir_institucional = exigir_roles("direccion", "secretariaAcademica", "administrador")


def _parsear_uuid(valor: str, *, nombre: str) -> uuid.UUID:
    try:
        return uuid.UUID(valor.strip())
    except ValueError as err:
        raise ErrorAplicacion(
            title=f"{nombre} no encontrado",
            detail=f"No existe el identificador '{valor}'.",
            status_code=404,
        ) from err


def _traducir_institucion(error: InstitucionError) -> ErrorAplicacion:
    return ErrorAplicacion(
        title=error.titulo,
        detail=str(error),
        status_code=error.estado_http,
        error_type=error.tipo,
    )


@router.get("/estudiantes/{estudiante_id}/libretas", response_model=LibretasOut)
def obtener_libretas_estudiante(
    estudiante_id: str,
    apoderado_id: str | None = None,
    verificar_pertenencia: VerificadorPertenencia = Depends(obtener_verificador_pertenencia),
    _: UsuarioAutenticado = Depends(_exigir_estudiante_o_apoderado),
    servicio: ServicioReportes = Depends(obtener_servicio_reportes),
) -> LibretasOut:
    """Devuelve las libretas trimestrales y la situación final del estudiante (RF15, RF28, DA05)."""
    verificar_pertenencia(apoderado_id, estudiante_id)
    est_uuid = _parsear_uuid(estudiante_id, nombre="Estudiante")
    try:
        return servicio.obtener_libretas_estudiante(est_uuid)
    except ReportesError as error:
        raise error_http(error) from error
    except InstitucionError as error:
        raise _traducir_institucion(error) from error


@router.get("/estudiantes/{estudiante_id}/libretas/{trimestre_id}/descarga", response_model=UrlDescargaOut)
def obtener_url_descarga_libreta(
    estudiante_id: str,
    trimestre_id: int,
    request: Request,
    apoderado_id: str | None = None,
    verificar_pertenencia: VerificadorPertenencia = Depends(obtener_verificador_pertenencia),
    actor: UsuarioAutenticado = Depends(_exigir_estudiante_o_apoderado),
    servicio: ServicioReportes = Depends(obtener_servicio_reportes),
) -> UrlDescargaOut:
    """Devuelve URL firmada temporal de 15 min si la libreta está publicada (RF15, RF27, RF29, RC05)."""
    verificar_pertenencia(apoderado_id, estudiante_id)
    est_uuid = _parsear_uuid(estudiante_id, nombre="Estudiante")
    try:
        return servicio.generar_descarga_libreta(
            actor, estudiante_id=est_uuid, trimestre_numero=trimestre_id, ip=ip_cliente(request)
        )
    except ReportesError as error:
        raise error_http(error) from error
    except InstitucionError as error:
        raise _traducir_institucion(error) from error


@router.get("/docentes/{docente_id}/siagie", response_model=ResumenSiagieDocenteOut)
def obtener_resumen_siagie_docente(
    docente_id: str,
    docente: tuple[UsuarioAutenticado, uuid.UUID] = Depends(obtener_personal_docente_reportes),
    servicio: ServicioReportes = Depends(obtener_servicio_reportes),
) -> ResumenSiagieDocenteOut:
    """Devuelve el estado de preparación SIAGIE de las secciones asignadas al docente (RF16)."""
    _, personal_id = docente
    try:
        return servicio.obtener_resumen_siagie_docente(personal_id=personal_id)
    except ReportesError as error:
        raise error_http(error) from error
    except InstitucionError as error:
        raise _traducir_institucion(error) from error


@router.post("/docentes/{docente_id}/siagie/{seccion_id}/descarga", response_model=UrlDescargaOut)
def generar_descarga_siagie_docente(
    docente_id: str,
    seccion_id: str,
    datos: SolicitudDescargaSiagieIn,
    request: Request,
    docente: tuple[UsuarioAutenticado, uuid.UUID] = Depends(obtener_personal_docente_reportes),
    servicio: ServicioReportes = Depends(obtener_servicio_reportes),
) -> UrlDescargaOut:
    """Genera URL firmada de Excel SIAGIE o Acta preliminar para una sección del docente (RF16, RC06)."""
    sec_uuid = _parsear_uuid(seccion_id, nombre="Sección")
    actor, personal_id = docente
    try:
        return servicio.exportar_siagie_docente(
            actor, personal_id=personal_id, seccion_id=sec_uuid, datos=datos, ip=ip_cliente(request)
        )
    except ReportesError as error:
        raise error_http(error) from error
    except InstitucionError as error:
        raise _traducir_institucion(error) from error


@router.get("/institucional/siagie", response_model=ResumenSiagieInstitucionalOut)
def obtener_resumen_siagie_institucional(
    _: UsuarioAutenticado = Depends(_exigir_institucional),
    servicio: ServicioReportes = Depends(obtener_servicio_reportes),
) -> ResumenSiagieInstitucionalOut:
    """Lista el estado de cierre de todas las secciones del año lectivo para Dirección y Secretaría (RF16)."""
    try:
        return servicio.obtener_resumen_siagie_institucional()
    except ReportesError as error:
        raise error_http(error) from error
    except InstitucionError as error:
        raise _traducir_institucion(error) from error


@router.post("/institucional/secciones/{seccion_id}/descarga", response_model=UrlDescargaOut)
def generar_descarga_siagie_institucional(
    seccion_id: str,
    datos: SolicitudDescargaSiagieIn,
    request: Request,
    actor: UsuarioAutenticado = Depends(_exigir_institucional),
    servicio: ServicioReportes = Depends(obtener_servicio_reportes),
) -> UrlDescargaOut:
    """Exporta Excel SIAGIE o Acta preliminar completa de una sección para Dirección o Secretaría (RF16)."""
    sec_uuid = _parsear_uuid(seccion_id, nombre="Sección")
    try:
        return servicio.exportar_siagie_institucional(
            actor, seccion_id=sec_uuid, datos=datos, ip=ip_cliente(request)
        )
    except ReportesError as error:
        raise error_http(error) from error
    except InstitucionError as error:
        raise _traducir_institucion(error) from error


@router_interno.post("/libretas-lote", response_model=ResultadoLoteLibretasOut)
def procesar_lote_libretas_worker(
    datos: LoteLibretasTareaIn,
    _: dict = Depends(exigir_worker_interno),
    servicio: ServicioReportes = Depends(obtener_servicio_reportes),
) -> ResultadoLoteLibretasOut:
    """Worker interno protegido por OIDC/token que genera el lote de libretas PDF de una sección (ADR-003)."""
    trim_uuid = _parsear_uuid(datos.trimestre_id, nombre="Trimestre")
    sec_uuid = _parsear_uuid(datos.seccion_id, nombre="Sección")
    try:
        return servicio.procesar_lote_libretas_seccion(
            trimestre_id=trim_uuid, seccion_id=sec_uuid, clave_lote=datos.clave_idempotencia
        )
    except ReportesError as error:
        raise error_http(error) from error
    except InstitucionError as error:
        raise _traducir_institucion(error) from error
