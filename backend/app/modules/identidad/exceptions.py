"""Excepciones de dominio del módulo identidad.

Son puras (sin FastAPI): cada una declara el estado HTTP y el título que el router usa para
construir la respuesta Problem Details (RFC 9457).
"""

_BASE_TIPO = "https://portal.mariscal.edu.pe/problemas"


class IdentidadError(Exception):
    estado_http = 400
    titulo = "Error de identidad"
    tipo = f"{_BASE_TIPO}/identidad"


class CredencialesInvalidasError(IdentidadError):
    """DNI inexistente, cuenta sin contraseña o contraseña incorrecta (no revela cuál)."""

    estado_http = 401
    titulo = "Credenciales inválidas"
    tipo = f"{_BASE_TIPO}/credenciales-invalidas"

    def __init__(self) -> None:
        super().__init__("El DNI o la contraseña no son correctos.")


class CuentaBloqueadaError(IdentidadError):
    """La cuenta fue bloqueada por el personal autorizado."""

    estado_http = 403
    titulo = "Cuenta bloqueada"
    tipo = f"{_BASE_TIPO}/cuenta-bloqueada"

    def __init__(self) -> None:
        super().__init__("Tu cuenta está bloqueada. Acude a Secretaría con tu DNI.")


class CuentaBloqueadaTemporalmenteError(IdentidadError):
    """Demasiados intentos fallidos (ADR-004)."""

    estado_http = 429
    titulo = "Demasiados intentos"
    tipo = f"{_BASE_TIPO}/demasiados-intentos"

    def __init__(self) -> None:
        super().__init__("Demasiados intentos fallidos. Vuelve a intentarlo en 15 minutos.")


class SesionInvalidaError(IdentidadError):
    estado_http = 401
    titulo = "Sesión no válida"
    tipo = f"{_BASE_TIPO}/sesion-invalida"

    def __init__(self, detalle: str = "Inicia sesión para continuar.") -> None:
        super().__init__(detalle)


class CsrfInvalidoError(IdentidadError):
    estado_http = 403
    titulo = "Token anti-CSRF inválido"
    tipo = f"{_BASE_TIPO}/csrf"

    def __init__(self) -> None:
        super().__init__("Falta o no coincide el token anti-CSRF de la sesión.")


class AccesoDenegadoError(IdentidadError):
    estado_http = 403
    titulo = "Acceso denegado"
    tipo = f"{_BASE_TIPO}/acceso-denegado"

    def __init__(self, detalle: str = "Tu rol no tiene permiso para esta operación.") -> None:
        super().__init__(detalle)


class CodigoActivacionInvalidoError(IdentidadError):
    estado_http = 422
    titulo = "No se pudo activar la cuenta"
    tipo = f"{_BASE_TIPO}/validacion"

    def __init__(self, detalle: str = "El código de activación no es válido o ya venció.") -> None:
        super().__init__(detalle)


class ContrasenaInvalidaError(IdentidadError):
    estado_http = 422
    titulo = "Contraseña no válida"
    tipo = f"{_BASE_TIPO}/validacion"


class CuentaNoEncontradaError(IdentidadError):
    estado_http = 404
    titulo = "Cuenta no encontrada"
    tipo = f"{_BASE_TIPO}/no-encontrado"


class AvisoNoDisponibleError(IdentidadError):
    estado_http = 404
    titulo = "Aviso de privacidad no disponible"
    tipo = f"{_BASE_TIPO}/no-encontrado"

    def __init__(self) -> None:
        super().__init__("No hay un aviso de privacidad vigente registrado.")
