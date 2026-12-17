"""Excepciones de dominio puras para el módulo de matrículas (sin dependencia de FastAPI)."""

from app.core.problemas import BASE_TIPO_PROBLEMA, TIPO_SIN_ANIO_LECTIVO

_BASE_TIPO = BASE_TIPO_PROBLEMA


class MatriculasError(Exception):
    """Error base de dominio del módulo matrículas."""

    estado_http = 400
    titulo = "Error en la gestión de matrículas"
    tipo = f"{_BASE_TIPO}/matriculas"


class AsignacionGradoIncompatibleError(MatriculasError):
    """Se lanza cuando el nivel o grado del estudiante no coincide con la sección (HTTP 422)."""

    estado_http = 422
    titulo = "Grado o nivel incompatible"
    tipo = f"{_BASE_TIPO}/validacion"


class MovimientoSeccionInvalidoError(MatriculasError):
    """Se lanza cuando se intenta mover a la misma sección o a otro grado/nivel (HTTP 422)."""

    estado_http = 422
    titulo = "Movimiento de sección inválido"
    tipo = f"{_BASE_TIPO}/validacion"


class DatosMatriculaInvalidosError(MatriculasError):
    """Se lanza cuando el código SIAGIE, nivel, grado o rol de la cuenta son inválidos (HTTP 422)."""

    estado_http = 422
    titulo = "Datos de matrícula inválidos"
    tipo = f"{_BASE_TIPO}/validacion"


class MatriculaDuplicadaError(MatriculasError):
    """Se lanza cuando el estudiante ya cuenta con matrícula en el año lectivo vigente (HTTP 409)."""

    estado_http = 409
    titulo = "Matrícula ya registrada"
    tipo = f"{_BASE_TIPO}/conflicto-estado"


class MatriculaNoEncontradaError(MatriculasError):
    """Se lanza cuando no existe la matrícula o el estudiante solicitado (HTTP 404)."""

    estado_http = 404
    titulo = "Matrícula no encontrada"
    tipo = f"{_BASE_TIPO}/no-encontrado"


class MatriculaSinAnioLectivoError(MatriculaNoEncontradaError):
    """Se lanza cuando no hay año lectivo vigente; comparte el tipo de problema de institución (HTTP 404)."""

    titulo = "Sin año lectivo vigente"
    tipo = TIPO_SIN_ANIO_LECTIVO


class PermisoMatriculaDenegadoError(MatriculasError):
    """Se lanza cuando el rol no tiene autorización para gestionar matrículas (HTTP 403)."""

    estado_http = 403
    titulo = "Permiso denegado"
    tipo = f"{_BASE_TIPO}/acceso-denegado"
