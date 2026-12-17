"""Excepciones de dominio puras para el módulo de personas.

Cada una declara el estado HTTP, el título y el tipo que el router usa para Problem Details.
"""

_BASE_TIPO = "https://portal.mariscal.edu.pe/problemas"


class PersonasError(Exception):
    """Error base de dominio del módulo personas."""

    estado_http = 400
    titulo = "Error en la gestión de cuentas"
    tipo = f"{_BASE_TIPO}/personas"


class DatosCuentaInvalidosError(PersonasError):
    """Se lanza cuando nombre, DNI o rol no cumplen el formato o política vigente (HTTP 422)."""

    estado_http = 422
    titulo = "Datos de cuenta inválidos"
    tipo = f"{_BASE_TIPO}/validacion"


class CuentaDuplicadaError(PersonasError):
    """Se lanza cuando el DNI ya está registrado en otra cuenta (HTTP 409)."""

    estado_http = 409
    titulo = "DNI duplicado"
    tipo = f"{_BASE_TIPO}/conflicto-estado"


class OperacionCuentaProtegidaError(PersonasError):
    """Se lanza al intentar editar, bloquear o restablecer una cuenta Administrador (HTTP 403)."""

    estado_http = 403
    titulo = "Cuenta protegida"
    tipo = f"{_BASE_TIPO}/acceso-denegado"


class PermisoCuentaDenegadoError(PersonasError):
    """El rol del usuario no puede gestionar la cuenta o el rol solicitado (RF14, HTTP 403)."""

    estado_http = 403
    titulo = "Acceso denegado"
    tipo = f"{_BASE_TIPO}/acceso-denegado"


class CuentaPersonaNoEncontradaError(PersonasError):
    estado_http = 404
    titulo = "Cuenta no encontrada"
    tipo = f"{_BASE_TIPO}/no-encontrado"


class FichaEstudianteConflictoError(PersonasError):
    """Código SIAGIE duplicado o distinto al de la ficha existente del estudiante (HTTP 409)."""

    estado_http = 409
    titulo = "Conflicto en la ficha del estudiante"
    tipo = f"{_BASE_TIPO}/conflicto-estado"


class DatosVinculoInvalidosError(PersonasError):
    """Rol incompatible o parentesco inválido al gestionar un vínculo apoderado-estudiante (HTTP 422)."""

    estado_http = 422
    titulo = "Datos de vínculo inválidos"
    tipo = f"{_BASE_TIPO}/validacion"


class VinculoConflictoError(PersonasError):
    """Estudiante sin ficha registrada o vínculo apoderado-estudiante ya existente (HTTP 409)."""

    estado_http = 409
    titulo = "No se puede registrar el vínculo"
    tipo = f"{_BASE_TIPO}/conflicto-estado"
