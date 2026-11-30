"""Excepciones de dominio puras para el módulo de auditoría (RF18, RF29, ADR-005).

Cada excepción declara el estado HTTP, título y tipo para Problem Details (RFC 9457).
"""

_BASE_TIPO = "https://portal.mariscal.edu.pe/problemas"


class AuditoriaError(Exception):
    """Error base de dominio del módulo de auditoría."""

    estado_http = 400
    titulo = "Error en la bitácora de auditoría"
    tipo = f"{_BASE_TIPO}/auditoria"


class FiltroAuditoriaInvalidoError(AuditoriaError):
    """El tipo de evento solicitado para filtrar la bitácora no es válido (HTTP 422)."""

    estado_http = 422
    titulo = "Filtro de auditoría inválido"
    tipo = f"{_BASE_TIPO}/validacion"

    def __init__(self, detalle: str = "El tipo de evento indicado para el filtro no es válido.") -> None:
        super().__init__(detalle)


class PermisoAuditoriaDenegadoError(AuditoriaError):
    """El rol del usuario autenticado no tiene acceso a la bitácora de auditoría (HTTP 403)."""

    estado_http = 403
    titulo = "Acceso denegado"
    tipo = f"{_BASE_TIPO}/acceso-denegado"

    def __init__(self, detalle: str = "Solo el Administrador o Dirección pueden consultar la bitácora.") -> None:
        super().__init__(detalle)
