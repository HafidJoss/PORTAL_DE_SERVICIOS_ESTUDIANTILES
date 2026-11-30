"""Excepciones de dominio del módulo de seguimiento (RF01, RF26, RF31, RFC 9457)."""


class SeguimientoError(Exception):
    """Error base del dominio de seguimiento."""

    estado_http: int = 400
    titulo: str = "Error de seguimiento"
    tipo: str = "urn:portal:error:seguimiento"


class SeccionSinAlcanceError(SeguimientoError):
    estado_http = 403
    titulo = "Sección fuera de alcance"
    tipo = "urn:portal:error:seguimiento:seccion-sin-alcance"


class CursoNoEncontradoError(SeguimientoError):
    estado_http = 404
    titulo = "Curso no encontrado"
    tipo = "urn:portal:error:seguimiento:curso-no-encontrado"


class CursorInvalidoError(SeguimientoError):
    estado_http = 422
    titulo = "Cursor de paginación inválido"
    tipo = "urn:portal:error:seguimiento:cursor-invalido"
