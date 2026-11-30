"""Excepciones de dominio del módulo de asistencia (RF19, RF20, RFC 9457)."""


class AsistenciaError(Exception):
    """Error base del dominio de asistencia."""

    estado_http: int = 400
    titulo: str = "Error de asistencia"
    tipo: str = "urn:portal:error:asistencia"


class CodigoAsistenciaInvalidoError(AsistenciaError):
    estado_http = 422
    titulo = "Código de asistencia inválido"
    tipo = "urn:portal:error:asistencia:codigo-invalido"


class EstudianteFueraDeNominaError(AsistenciaError):
    estado_http = 422
    titulo = "Estudiante fuera de nómina"
    tipo = "urn:portal:error:asistencia:estudiante-fuera-de-nomina"


class RespuestaJustificacionInvalidaError(AsistenciaError):
    estado_http = 422
    titulo = "Respuesta de justificación inválida"
    tipo = "urn:portal:error:asistencia:respuesta-invalida"


class IncidenciaNoJustificableError(AsistenciaError):
    estado_http = 400
    titulo = "Incidencia no justificable"
    tipo = "urn:portal:error:asistencia:incidencia-no-justificable"


class IncidenciaNoEncontradaError(AsistenciaError):
    estado_http = 404
    titulo = "Incidencia no encontrada"
    tipo = "urn:portal:error:asistencia:incidencia-no-encontrada"


class JustificacionNoEncontradaError(AsistenciaError):
    estado_http = 404
    titulo = "Justificación no encontrada"
    tipo = "urn:portal:error:asistencia:justificacion-no-encontrada"


class JustificacionYaResueltaError(AsistenciaError):
    estado_http = 409
    titulo = "Justificación ya resuelta"
    tipo = "urn:portal:error:asistencia:justificacion-ya-resuelta"
