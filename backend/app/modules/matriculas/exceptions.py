"""Excepciones de dominio puras para el módulo de matrículas (sin dependencia de FastAPI)."""

_BASE_TIPO = "https://portal.mariscal.edu.pe/problemas"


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


class MatriculaNoEncontradaError(MatriculasError):
    """Se lanza cuando no existe la matrícula o el estudiante solicitado (HTTP 404)."""

    estado_http = 404
    titulo = "Matrícula no encontrada"
    tipo = f"{_BASE_TIPO}/no-encontrado"


class PermisoMatriculaDenegadoError(MatriculasError):
    """Se lanza cuando el rol no tiene autorización para gestionar matrículas (HTTP 403)."""

    estado_http = 403
    titulo = "Permiso denegado"
    tipo = f"{_BASE_TIPO}/acceso-denegado"
