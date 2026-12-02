"""Endpoints de identidad: ingreso, sesión por cookie, activación y contraseña (RF14, RF29, ADR-004)."""

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse

from app.core.errores import ProblemDetail, respuesta_problema

from .dependencies import (
    borrar_cookies_sesion,
    error_http,
    escribir_cookies_sesion,
    ip_cliente,
    obtener_servicio_identidad,
    obtener_usuario_actual,
)
from .exceptions import IdentidadError
from .schemas import (
    ActivacionIn,
    ActivacionOut,
    AvisoPrivacidadOut,
    CambioContrasenaIn,
    LoginIn,
    MensajeOperacionOut,
    SesionOut,
)
from .service import ServicioIdentidad, UsuarioAutenticado

router = APIRouter(prefix="/identidad", tags=["identidad"])

_RESPUESTAS_INGRESO = {
    401: {"model": ProblemDetail, "description": "Credenciales inválidas"},
    403: {"model": ProblemDetail, "description": "Cuenta bloqueada"},
    429: {"model": ProblemDetail, "description": "Demasiados intentos fallidos"},
}

# Descripciones explícitas: sin ellas FastAPI usa la frase de http.HTTPStatus, que cambia entre
# versiones de Python (422 es "Unprocessable Entity" en 3.12 y "Unprocessable Content" desde 3.13).
_RESPUESTAS_ACTIVACION = {
    422: {"model": ProblemDetail, "description": "Código de activación o datos inválidos"},
    429: {"model": ProblemDetail, "description": "Demasiados intentos fallidos"},
}


@router.post("/login", response_model=SesionOut, responses=_RESPUESTAS_INGRESO)
def iniciar_sesion(
    datos: LoginIn,
    request: Request,
    response: Response,
    servicio: ServicioIdentidad = Depends(obtener_servicio_identidad),
) -> SesionOut | JSONResponse:
    """Verifica DNI y contraseña y emite la cookie de sesión `__session` y el token anti-CSRF."""
    try:
        emitida = servicio.iniciar_sesion(datos.dni, datos.contrasena, ip=ip_cliente(request))
    except IdentidadError as error:
        # Se responde sin propagar la excepción para confirmar el contador de intentos fallidos.
        return respuesta_problema(request, error_http(error))
    escribir_cookies_sesion(response, emitida)
    return SesionOut(autenticado=True, usuario=servicio.obtener_perfil(emitida.usuario_id))


@router.post("/activar", response_model=ActivacionOut, responses=_RESPUESTAS_ACTIVACION)
def activar_cuenta(
    datos: ActivacionIn,
    request: Request,
    servicio: ServicioIdentidad = Depends(obtener_servicio_identidad),
) -> ActivacionOut | JSONResponse:
    """Activa una cuenta pendiente con su código de un solo uso y la aceptación del aviso (RF29)."""
    try:
        servicio.activar_cuenta(
            datos.dni,
            datos.codigo_activacion,
            datos.nueva_contrasena,
            acepta_privacidad=datos.acepta_privacidad,
            ip=ip_cliente(request),
        )
    except IdentidadError as error:
        return respuesta_problema(request, error_http(error))
    return ActivacionOut(activada=True, mensaje="Cuenta activada correctamente.")


@router.post("/logout", response_model=MensajeOperacionOut)
def cerrar_sesion(
    request: Request,
    response: Response,
    usuario: UsuarioAutenticado = Depends(obtener_usuario_actual),
    servicio: ServicioIdentidad = Depends(obtener_servicio_identidad),
) -> MensajeOperacionOut:
    """Cierra la sesión en todos los dispositivos (incrementa `versionSesion`)."""
    servicio.cerrar_sesion(usuario, ip=ip_cliente(request))
    borrar_cookies_sesion(response)
    return MensajeOperacionOut(mensaje="Sesión cerrada correctamente.")


@router.get("/sesion", response_model=SesionOut)
def obtener_sesion(
    usuario: UsuarioAutenticado = Depends(obtener_usuario_actual),
    servicio: ServicioIdentidad = Depends(obtener_servicio_identidad),
) -> SesionOut:
    """Devuelve el perfil del usuario autenticado por la cookie de sesión."""
    return SesionOut(autenticado=True, usuario=servicio.obtener_perfil(usuario.id))


@router.post("/cambiar-contrasena", response_model=MensajeOperacionOut)
def cambiar_contrasena(
    datos: CambioContrasenaIn,
    request: Request,
    response: Response,
    usuario: UsuarioAutenticado = Depends(obtener_usuario_actual),
    servicio: ServicioIdentidad = Depends(obtener_servicio_identidad),
) -> MensajeOperacionOut:
    """Cambia la contraseña propia; invalida las demás sesiones y mantiene la actual."""
    try:
        nueva = servicio.cambiar_contrasena(
            usuario, datos.contrasena_actual, datos.nueva_contrasena, ip=ip_cliente(request)
        )
    except IdentidadError as error:
        raise error_http(error) from error
    escribir_cookies_sesion(response, nueva)
    return MensajeOperacionOut(mensaje="Contraseña actualizada correctamente.")


@router.get("/aviso-privacidad", response_model=AvisoPrivacidadOut)
def obtener_aviso_privacidad(servicio: ServicioIdentidad = Depends(obtener_servicio_identidad)) -> AvisoPrivacidadOut:
    """Devuelve el aviso de privacidad vigente registrado en la base (RF29)."""
    try:
        return servicio.aviso_vigente()
    except IdentidadError as error:
        raise error_http(error) from error
