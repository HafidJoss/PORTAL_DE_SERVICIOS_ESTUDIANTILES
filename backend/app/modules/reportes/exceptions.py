"""Excepciones de dominio del módulo de reportes (RF15, RF16, RF27, RF30, RFC 9457)."""


class ReportesError(Exception):
    """Error base del dominio de reportes."""

    estado_http: int = 400
    titulo: str = "Error de reportes"
    tipo: str = "urn:portal:error:reportes"


class LibretaNoPublicadaError(ReportesError):
    estado_http = 409
    titulo = "Libreta no publicada"
    tipo = "urn:portal:error:reportes:libreta-no-publicada"


class CierreIncompletoExportacionError(ReportesError):
    estado_http = 409
    titulo = "Cierre incompleto para exportación"
    tipo = "urn:portal:error:reportes:cierre-incompleto"


class DocumentoNoDisponibleError(ReportesError):
    estado_http = 404
    titulo = "Documento no disponible"
    tipo = "urn:portal:error:reportes:documento-no-disponible"


class AlcanceExportacionDenegadoError(ReportesError):
    estado_http = 403
    titulo = "Exportación fuera de alcance"
    tipo = "urn:portal:error:reportes:alcance-denegado"
