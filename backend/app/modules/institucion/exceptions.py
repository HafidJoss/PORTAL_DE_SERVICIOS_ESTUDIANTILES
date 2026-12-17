"""Excepciones de dominio puras para el módulo de institución (sin dependencia de FastAPI)."""

from app.core.problemas import BASE_TIPO_PROBLEMA, TIPO_SIN_ANIO_LECTIVO

_BASE_TIPO = BASE_TIPO_PROBLEMA


class InstitucionError(Exception):
    """Error base de dominio del módulo institución."""

    estado_http = 400
    titulo = "Error en la gestión institucional"
    tipo = f"{_BASE_TIPO}/institucion"


class TransicionTrimestreInvalidaError(InstitucionError):
    """Se lanza cuando la transición o publicación no es válida para el estado actual (HTTP 409)."""

    estado_http = 409
    titulo = "Transición de trimestre no permitida"
    tipo = f"{_BASE_TIPO}/conflicto-estado"


class DatosReaperturaInvalidosError(InstitucionError):
    """Se lanza cuando faltan el motivo mínimo o la autorización UGEL en reapertura (HTTP 422)."""

    estado_http = 422
    titulo = "Datos de reapertura incompletos"
    tipo = f"{_BASE_TIPO}/validacion"


class SeccionDuplicadaError(InstitucionError):
    """Se lanza al intentar crear una sección con una letra ya ocupada en el grado (HTTP 409)."""

    estado_http = 409
    titulo = "Sección duplicada"
    tipo = f"{_BASE_TIPO}/conflicto-estado"


class SeccionConEstudiantesError(InstitucionError):
    """Se lanza al intentar eliminar una sección que aún tiene estudiantes asignados (HTTP 409)."""

    estado_http = 409
    titulo = "Sección con estudiantes"
    tipo = f"{_BASE_TIPO}/conflicto-estado"


class SeccionConHistorialError(InstitucionError):
    """Se lanza al intentar eliminar una sección que tiene historial académico o de asistencia (HTTP 409)."""

    estado_http = 409
    titulo = "Sección con historial"
    tipo = f"{_BASE_TIPO}/conflicto-estado"


class DatosCatalogoInvalidosError(InstitucionError):
    """Se lanza cuando nivel, grado o letra están fuera de los límites permitidos (HTTP 422)."""

    estado_http = 422
    titulo = "Datos de catálogo inválidos"
    tipo = f"{_BASE_TIPO}/validacion"


class ConflictoVersionTrimestreError(InstitucionError):
    """Se lanza cuando la versión del trimestre fue modificada concurrentemente (HTTP 409)."""

    estado_http = 409
    titulo = "Conflicto de edición concurrente"
    tipo = f"{_BASE_TIPO}/conflicto-estado"


class RecursoInstitucionNoEncontradoError(InstitucionError):
    """Se lanza cuando no existe el trimestre, sección, asignatura o solicitud consultada (HTTP 404)."""

    estado_http = 404
    titulo = "Recurso no encontrado"
    tipo = f"{_BASE_TIPO}/no-encontrado"


class SinAnioLectivoVigenteError(RecursoInstitucionNoEncontradoError):
    """Se lanza cuando no hay año lectivo vigente; tiene un tipo propio para la interfaz (HTTP 404)."""

    titulo = "Sin año lectivo vigente"
    tipo = TIPO_SIN_ANIO_LECTIVO


class AnioLectivoDuplicadoError(InstitucionError):
    """Se lanza al abrir un año lectivo que ya existe (HTTP 409)."""

    estado_http = 409
    titulo = "Año lectivo duplicado"
    tipo = f"{_BASE_TIPO}/conflicto-estado"


class AreaConAsignacionesError(InstitucionError):
    """Se lanza al desactivar un área con docentes asignados en el año vigente (HTTP 409)."""

    estado_http = 409
    titulo = "Área con docentes asignados"
    tipo = f"{_BASE_TIPO}/conflicto-estado"


class PermisoInstitucionDenegadoError(InstitucionError):
    """Se lanza cuando el rol del usuario no tiene permiso para operar el trimestre o catálogo (HTTP 403)."""

    estado_http = 403
    titulo = "Permiso denegado"
    tipo = f"{_BASE_TIPO}/acceso-denegado"
