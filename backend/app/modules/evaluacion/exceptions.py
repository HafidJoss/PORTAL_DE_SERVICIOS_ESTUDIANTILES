"""Excepciones de dominio del módulo de evaluación CNEB (RF05–RF08, RF22, RF28, RFC 9457)."""


class EvaluacionError(Exception):
    """Error base del dominio de evaluación."""

    estado_http: int = 400
    titulo: str = "Error de evaluación"
    tipo: str = "urn:portal:error:evaluacion"


class ValidacionCnebError(EvaluacionError):
    estado_http = 422
    titulo = "Validación normativa CNEB"
    tipo = "urn:portal:error:evaluacion:validacion-cneb"


class PeriodoCerradoError(EvaluacionError):
    estado_http = 409
    titulo = "Periodo fuera de etapa"
    tipo = "urn:portal:error:evaluacion:periodo-cerrado"


class ConflictoVersionError(EvaluacionError):
    estado_http = 409
    titulo = "Conflicto de versión"
    tipo = "urn:portal:error:evaluacion:conflicto-version"


class RecursoEvaluacionNoEncontradoError(EvaluacionError):
    estado_http = 404
    titulo = "Recurso de evaluación no encontrado"
    tipo = "urn:portal:error:evaluacion:no-encontrado"
