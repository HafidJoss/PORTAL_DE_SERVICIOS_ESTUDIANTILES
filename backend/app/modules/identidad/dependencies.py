"""Dependencias de FastAPI de identidad: sesión por cookie, CSRF y roles (ADR-004).

`identidad` es transversal: los demás módulos usan `obtener_usuario_actual` y `exigir_roles`
en lugar de cualquier header de rol enviado por el cliente.
"""

from collections.abc import Callable
from datetime import UTC, datetime

from fastapi import Depends, Request, Response
from sqlalchemy.orm import Session

from app.core.config import obtener_configuracion
from app.core.database import obtener_sesion_bd
from app.core.directorio import obtener_directorio
from app.core.errores import ErrorAplicacion
from app.core.roles import etiqueta_rol

from .exceptions import AccesoDenegadoError, IdentidadError
from .repository import RepositorioIdentidadBD
from .service import ServicioIdentidad, SesionEmitida, UsuarioAutenticado

COOKIE_SESION = "__session"  # única cookie que reenvía Firebase Hosting
COOKIE_CSRF = "csrf_token"
HEADER_CSRF = "X-CSRF-Token"


def error_http(error: IdentidadError) -> ErrorAplicacion:
    return ErrorAplicacion(title=error.titulo, detail=str(error), status_code=error.estado_http, error_type=error.tipo)


def ip_cliente(request: Request) -> str:
    reenviada = request.headers.get("x-forwarded-for")
    if reenviada:
        return reenviada.split(",")[0].strip()
    return request.client.host if request.client else "desconocida"


def obtener_servicio_identidad(sesion: Session = Depends(obtener_sesion_bd)) -> ServicioIdentidad:
    return ServicioIdentidad(RepositorioIdentidadBD(sesion), sesion=sesion, directorio=obtener_directorio())


def escribir_cookies_sesion(response: Response, emitida: SesionEmitida) -> None:
    configuracion = obtener_configuracion()
    segundos = max(int((emitida.expira - datetime.now(UTC)).total_seconds()), 0)
    response.set_cookie(
        COOKIE_SESION,
        emitida.token,
        max_age=segundos,
        httponly=True,
        secure=configuracion.cookie_segura,
        samesite="lax",
        path="/",
    )
    response.set_cookie(
        COOKIE_CSRF,
        emitida.csrf,
        max_age=segundos,
        httponly=False,
        secure=configuracion.cookie_segura,
        samesite="strict",
        path="/",
    )


def borrar_cookies_sesion(response: Response) -> None:
    response.delete_cookie(COOKIE_SESION, path="/")
    response.delete_cookie(COOKIE_CSRF, path="/")


def obtener_usuario_actual(
    request: Request,
    response: Response,
    servicio: ServicioIdentidad = Depends(obtener_servicio_identidad),
) -> UsuarioAutenticado:
    """Valida la cookie de sesión (y el CSRF en mutaciones); renueva la cookie si corresponde."""
    try:
        usuario, renovada = servicio.autenticar(
            request.cookies.get(COOKIE_SESION),
            metodo=request.method,
            csrf_recibido=request.headers.get(HEADER_CSRF),
        )
    except IdentidadError as error:
        raise error_http(error) from error
    if renovada is not None:
        escribir_cookies_sesion(response, renovada)
    return usuario


def exigir_roles(*roles: str) -> Callable[..., UsuarioAutenticado]:
    """Dependencia que admite solo los roles indicados (valores físicos de enumRol)."""
    permitidos = frozenset(roles)
    etiquetas = ", ".join(etiqueta_rol(rol) for rol in roles)

    def dependencia(usuario: UsuarioAutenticado = Depends(obtener_usuario_actual)) -> UsuarioAutenticado:
        if usuario.rol not in permitidos:
            raise error_http(AccesoDenegadoError(f"Esta operación es exclusiva de: {etiquetas}."))
        return usuario

    return dependencia
