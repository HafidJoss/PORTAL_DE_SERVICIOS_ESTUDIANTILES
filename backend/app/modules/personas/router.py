"""Endpoints de personas: gestión de cuentas y roles por DNI sobre PostgreSQL (RF04, RF14, RF18)."""

import uuid

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.core.database import obtener_sesion_bd
from app.core.errores import ErrorAplicacion, ProblemDetail
from app.modules.auditoria.dependencies import obtener_servicio_auditoria
from app.modules.auditoria.service import ServicioAuditoria
from app.modules.identidad.dependencies import exigir_roles, ip_cliente, obtener_servicio_identidad
from app.modules.identidad.exceptions import IdentidadError
from app.modules.identidad.service import ServicioIdentidad, UsuarioAutenticado

from .exceptions import CuentaPersonaNoEncontradaError, PersonasError
from .repository import RepositorioPersonasBD
from .schemas import (
    CambiarEstadoCuentaIn,
    CuentaCodigoGeneradoOut,
    CuentaPersonaCreateIn,
    CuentaPersonaOut,
    CuentaPersonaUpdateIn,
    FiltroEstadoCuenta,
    ListaCuentasPersonasOut,
    VinculoCreateIn,
    VinculosApoderadoOut,
)
from .service import ServicioPersonas

router = APIRouter(prefix="/personas", tags=["personas"])

# RF14: gestionan cuentas el Administrador, Dirección y Secretaría Académica;
# el detalle por rol objetivo lo decide el service.
_gestor = exigir_roles("administrador", "direccion", "secretariaAcademica")
_RESPUESTAS_PROBLEMA: dict[int | str, dict[str, object]] = {
    403: {"model": ProblemDetail},
    404: {"model": ProblemDetail},
    409: {"model": ProblemDetail},
    422: {"model": ProblemDetail},
}


def _servicio(
    sesion: Session = Depends(obtener_sesion_bd),
    identidad: ServicioIdentidad = Depends(obtener_servicio_identidad),
    auditoria: ServicioAuditoria = Depends(obtener_servicio_auditoria),
) -> ServicioPersonas:
    return ServicioPersonas(RepositorioPersonasBD(sesion), identidad, auditoria=auditoria, sesion=sesion)


def _http(error: PersonasError | IdentidadError) -> ErrorAplicacion:
    return ErrorAplicacion(title=error.titulo, detail=str(error), status_code=error.estado_http, error_type=error.tipo)


def _uuid(cuenta_id: str) -> uuid.UUID:
    try:
        return uuid.UUID(cuenta_id)
    except ValueError as error:
        raise _http(CuentaPersonaNoEncontradaError(f"No existe la cuenta '{cuenta_id}'.")) from error


@router.get("/cuentas", response_model=ListaCuentasPersonasOut)
def listar_cuentas_personas(
    estado: FiltroEstadoCuenta = Query(default="todas"),
    rol: str = Query(default="Todos"),
    q: str = Query(default=""),
    actor: UsuarioAutenticado = Depends(_gestor),
    servicio: ServicioPersonas = Depends(_servicio),
) -> ListaCuentasPersonasOut:
    """Lista las cuentas filtradas por estado, rol y búsqueda por nombre o DNI."""
    try:
        return servicio.listar(actor, estado=estado, rol=rol, q=q)
    except (PersonasError, IdentidadError) as error:
        raise _http(error) from error


@router.post("/cuentas", response_model=CuentaCodigoGeneradoOut, status_code=201)
def crear_cuenta_persona(
    datos: CuentaPersonaCreateIn,
    request: Request,
    actor: UsuarioAutenticado = Depends(_gestor),
    servicio: ServicioPersonas = Depends(_servicio),
) -> CuentaCodigoGeneradoOut:
    """Crea una cuenta pendiente; el código de activación de 6 caracteres se entrega una sola vez."""
    try:
        return servicio.crear(actor, nombre=datos.nombre, dni=datos.dni, rol=datos.rol, ip=ip_cliente(request))
    except (PersonasError, IdentidadError) as error:
        raise _http(error) from error


@router.patch("/cuentas/{cuenta_id}", response_model=CuentaPersonaOut)
def editar_cuenta_persona(
    cuenta_id: str,
    datos: CuentaPersonaUpdateIn,
    request: Request,
    actor: UsuarioAutenticado = Depends(_gestor),
    servicio: ServicioPersonas = Depends(_servicio),
) -> CuentaPersonaOut:
    """Edita nombre, DNI o rol de una cuenta no administradora registrando auditoría."""
    try:
        return servicio.editar(
            actor, _uuid(cuenta_id), nombre=datos.nombre, dni=datos.dni, rol=datos.rol, ip=ip_cliente(request)
        )
    except (PersonasError, IdentidadError) as error:
        raise _http(error) from error


@router.post("/cuentas/{cuenta_id}/restablecer-codigo", response_model=CuentaCodigoGeneradoOut)
def restablecer_codigo_cuenta(
    cuenta_id: str,
    request: Request,
    actor: UsuarioAutenticado = Depends(_gestor),
    servicio: ServicioPersonas = Depends(_servicio),
) -> CuentaCodigoGeneradoOut:
    """Genera un nuevo código de activación y restablece la contraseña (solo Administrador, RF14)."""
    try:
        return servicio.restablecer(actor, _uuid(cuenta_id), ip=ip_cliente(request))
    except (PersonasError, IdentidadError) as error:
        raise _http(error) from error


@router.patch("/cuentas/{cuenta_id}/estado", response_model=CuentaPersonaOut)
def cambiar_estado_cuenta_persona(
    cuenta_id: str,
    datos: CambiarEstadoCuentaIn,
    request: Request,
    actor: UsuarioAutenticado = Depends(_gestor),
    servicio: ServicioPersonas = Depends(_servicio),
) -> CuentaPersonaOut:
    """Bloquea (cerrando sus sesiones) o desbloquea una cuenta no administradora registrando auditoría."""
    try:
        return servicio.cambiar_estado(actor, _uuid(cuenta_id), datos.estado, ip=ip_cliente(request))
    except (PersonasError, IdentidadError) as error:
        raise _http(error) from error


@router.get(
    "/cuentas/{cuenta_id}/vinculos",
    response_model=VinculosApoderadoOut,
    responses=_RESPUESTAS_PROBLEMA,
)
def listar_vinculos_apoderado(
    cuenta_id: str,
    actor: UsuarioAutenticado = Depends(_gestor),
    servicio: ServicioPersonas = Depends(_servicio),
) -> VinculosApoderadoOut:
    """Lista los estudiantes vinculados a una cuenta de apoderado (RF04, DA05)."""
    try:
        return servicio.listar_vinculos(actor, _uuid(cuenta_id))
    except (PersonasError, IdentidadError) as error:
        raise _http(error) from error


@router.post(
    "/cuentas/{cuenta_id}/vinculos",
    response_model=VinculosApoderadoOut,
    status_code=201,
    responses=_RESPUESTAS_PROBLEMA,
)
def crear_vinculo_apoderado(
    cuenta_id: str,
    datos: VinculoCreateIn,
    request: Request,
    actor: UsuarioAutenticado = Depends(_gestor),
    servicio: ServicioPersonas = Depends(_servicio),
) -> VinculosApoderadoOut:
    """Vincula un apoderado con un estudiante que ya cuenta con ficha SIAGIE (RF04, RF18)."""
    try:
        return servicio.vincular(
            actor,
            _uuid(cuenta_id),
            estudiante_persona_id=_uuid(datos.estudiante_persona_id),
            parentesco=datos.parentesco,
            es_principal=datos.es_principal,
            ip=ip_cliente(request),
        )
    except (PersonasError, IdentidadError) as error:
        raise _http(error) from error


@router.delete(
    "/cuentas/{cuenta_id}/vinculos/{estudiante_persona_id}",
    response_model=VinculosApoderadoOut,
    responses=_RESPUESTAS_PROBLEMA,
)
def eliminar_vinculo_apoderado(
    cuenta_id: str,
    estudiante_persona_id: str,
    request: Request,
    actor: UsuarioAutenticado = Depends(_gestor),
    servicio: ServicioPersonas = Depends(_servicio),
) -> VinculosApoderadoOut:
    """Desvincula un apoderado de un estudiante registrando auditoría (RF04, RF18)."""
    try:
        return servicio.desvincular(
            actor,
            _uuid(cuenta_id),
            _uuid(estudiante_persona_id),
            ip=ip_cliente(request),
        )
    except (PersonasError, IdentidadError) as error:
        raise _http(error) from error
