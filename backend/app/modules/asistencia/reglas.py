"""Reglas puras de dominio del módulo de asistencia (RF19, RF20, sin BD ni HTTP)."""

from collections.abc import Iterable
from datetime import date

from .exceptions import (
    CodigoAsistenciaInvalidoError,
    JustificacionYaResueltaError,
    RespuestaJustificacionInvalidaError,
)

CODIGOS_ASISTENCIA_VALIDOS: tuple[str, ...] = ("P", "T", "F", "FJ", "TJ", "FE")

_UI_A_BD: dict[str, str] = {
    "P": "p",
    "T": "t",
    "F": "f",
    "FJ": "fj",
    "TJ": "tj",
    "FE": "fe",
}
_BD_A_UI: dict[str, str] = {v: k for k, v in _UI_A_BD.items()}

_ETIQUETAS_CODIGO: dict[str, str] = {
    "P": "Presente",
    "T": "Tardanza",
    "F": "Falta",
    "FJ": "Falta justificada",
    "TJ": "Tardanza justificada",
    "FE": "Feriado",
}

_ESTADO_JUSTIFICACION_A_UI: dict[str, str] = {
    "enRevision": "en_revision",
    "aprobada": "aprobada",
    "rechazada": "rechazada",
}

_DIAS_CORTOS_ES: tuple[str, ...] = ("Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom")
_MESES_CORTOS_ES: tuple[str, ...] = (
    "ene",
    "feb",
    "mar",
    "abr",
    "may",
    "jun",
    "jul",
    "ago",
    "sep",
    "oct",
    "nov",
    "dic",
)


def codigo_ui_a_bd(codigo: str) -> str:
    """Valida y convierte un código de asistencia UI (`P`, `T`, `F`, `FJ`, `TJ`, `FE`) al enum de BD."""
    normalizado = codigo.strip().upper() if isinstance(codigo, str) else ""
    if normalizado not in _UI_A_BD:
        raise CodigoAsistenciaInvalidoError(
            f"El código de asistencia '{codigo}' no es válido. Permitidos: {', '.join(CODIGOS_ASISTENCIA_VALIDOS)}."
        )
    return _UI_A_BD[normalizado]


def codigo_bd_a_ui(codigo_bd: str) -> str:
    """Convierte el valor del enum `enumCodigoAsistencia` a su código visible en mayúsculas."""
    limpio = codigo_bd.strip().lower()
    if limpio not in _BD_A_UI:
        raise CodigoAsistenciaInvalidoError(f"Código de asistencia desconocido en BD: '{codigo_bd}'.")
    return _BD_A_UI[limpio]


def etiqueta_codigo_asistencia(codigo: str) -> str:
    """Devuelve la descripción legible en español de un código de asistencia."""
    normalizado = codigo.strip().upper()
    if normalizado not in _ETIQUETAS_CODIGO:
        raise CodigoAsistenciaInvalidoError(f"Código de asistencia desconocido: '{codigo}'.")
    return _ETIQUETAS_CODIGO[normalizado]


def estado_justificacion_bd_a_ui(estado_bd: str) -> str:
    """Traduce `enumEstadoJustificacion` (`enRevision`) al contrato API (`en_revision`)."""
    return _ESTADO_JUSTIFICACION_A_UI.get(estado_bd, estado_bd)


def puede_justificarse(codigo_bd: str, *, tiene_justificacion: bool) -> bool:
    """Solo faltas (`f`) y tardanzas (`t`) sin justificación previa admiten solicitud del apoderado."""
    return codigo_bd.lower() in {"f", "t"} and not tiene_justificacion


def validar_resolucion_justificacion(
    *,
    estado_actual: str,
    codigo_registro_actual: str,
    accion: str,
    respuesta: str | None,
) -> tuple[str, str, str]:
    """Valida la resolución de una justificación por el Auxiliar (RF19, RF20).

    Retorna `(nuevo_estado_bd, nuevo_codigo_registro_bd, respuesta_limpia)`.
    """
    if estado_actual != "enRevision":
        raise JustificacionYaResueltaError(
            "La justificación ya fue resuelta anteriormente y no admite una nueva decisión."
        )

    accion_norm = accion.strip().lower()
    respuesta_limpia = (respuesta or "").strip()

    if accion_norm == "rechazar":
        if len(respuesta_limpia) < 5:
            raise RespuestaJustificacionInvalidaError(
                "Al rechazar una justificación debes ingresar una respuesta explicativa de al menos 5 caracteres."
            )
        return "rechazada", codigo_registro_actual.lower(), respuesta_limpia

    if accion_norm == "aprobar":
        codigo_norm = codigo_registro_actual.lower()
        if codigo_norm == "f":
            nuevo_codigo = "fj"
        elif codigo_norm == "t":
            nuevo_codigo = "tj"
        else:
            nuevo_codigo = codigo_norm
        texto_final = respuesta_limpia or "Justificación aprobada por el auxiliar de educación."
        return "aprobada", nuevo_codigo, texto_final

    raise RespuestaJustificacionInvalidaError("La acción de resolución debe ser 'aprobar' o 'rechazar'.")


def calcular_kpis_mensuales(codigos_bd: Iterable[str]) -> dict[str, int | str]:
    """Calcula KPIs mensuales de asistencia excluyendo feriados (`fe`) del denominador."""
    presentes = 0
    tardanzas = 0
    faltas = 0
    justificadas = 0
    for codigo in codigos_bd:
        c = codigo.lower()
        if c == "p":
            presentes += 1
        elif c == "t":
            tardanzas += 1
        elif c == "f":
            faltas += 1
        elif c in {"fj", "tj"}:
            justificadas += 1

    dias_habiles = presentes + tardanzas + faltas + justificadas
    if dias_habiles == 0:
        porcentaje = 100
    else:
        porcentaje = round(((dias_habiles - faltas) / dias_habiles) * 100)
    return {
        "porcentaje": f"{porcentaje}%",
        "presentes": presentes,
        "tardanzas": tardanzas,
        "faltas": faltas,
        "justificadas": justificadas,
    }


def formatear_fecha_incidencia(fecha: date) -> str:
    """Formatea una fecha como 'Mié 4 nov' para la lista de incidencias."""
    dia_semana = _DIAS_CORTOS_ES[fecha.weekday()]
    mes = _MESES_CORTOS_ES[fecha.month - 1]
    return f"{dia_semana} {fecha.day} {mes}"
