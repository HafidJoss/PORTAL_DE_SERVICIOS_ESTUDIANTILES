"""Esquemas Pydantic de entrada y salida para el módulo de asistencia."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

CodigoAsistencia = Literal["P", "T", "F", "FJ", "TJ", "FE", ""]
CodigoAsistenciaRegistro = Literal["P", "T", "F", "FJ", "TJ", "FE"]


class DiaAsistenciaOut(BaseModel):
    """Celda del calendario laboral de asistencia."""

    dia: int | None = None
    codigo: CodigoAsistencia
    nombre_estado: str
    seccion: str = ""


class IncidenciaAsistenciaOut(BaseModel):
    """Detalle de tardanza, falta o justificación del mes."""

    id: str = ""
    fecha: str
    codigo: Literal["T", "F", "FJ", "TJ", "FE"]
    nombre_estado: str
    detalle: str
    seccion: str = ""
    puede_justificar: bool = False
    justificacion_enviada: bool = False


class JustificacionCreateIn(BaseModel):
    """Solicitud escrita de justificación enviada por el apoderado (RF20, RC08)."""

    incidencia_id: str = Field(..., min_length=1, max_length=60)
    motivo: str = Field(..., min_length=2, max_length=80)
    detalle: str = Field(..., min_length=5, max_length=500)


class JustificacionOut(BaseModel):
    """Respuesta al registrar una justificación de asistencia."""

    id: str
    incidencia_id: str
    estudiante_id: str
    estado: Literal["en_revision", "aprobada", "rechazada"]
    motivo: str
    detalle: str
    mensaje: str


class KpisAsistenciaOut(BaseModel):
    """Resumen numérico mensual de asistencia."""

    porcentaje: str
    presentes: int
    tardanzas: int
    faltas: int
    justificadas: int


class AsistenciaMesOut(BaseModel):
    """Respuesta mensual de asistencia para un estudiante."""

    estudiante_id: str
    mes: int
    anio: int
    seccion: str
    kpis: KpisAsistenciaOut
    dias: list[DiaAsistenciaOut]
    incidencias: list[IncidenciaAsistenciaOut]


class RegistroDiarioItemIn(BaseModel):
    """Marcación individual de asistencia diaria para un estudiante (RF19)."""

    estudiante_id: str = Field(..., min_length=1, max_length=60)
    codigo: str = Field(..., min_length=1, max_length=5)
    observacion: str | None = Field(default=None, max_length=200)


class RegistroDiarioMasivoIn(BaseModel):
    """Carga masiva idempotente de asistencia de una sección en una fecha (RF19)."""

    fecha: date
    registros: list[RegistroDiarioItemIn] = Field(..., min_length=1)


class FilaAsistenciaDiariaOut(BaseModel):
    """Estado diario de asistencia de un estudiante dentro de la nómina de sección."""

    estudiante_id: str
    nombre: str
    codigo_siagie: str
    codigo: CodigoAsistencia
    nombre_estado: str
    observacion: str | None = None
    justificacion_pendiente: bool = False


class AsistenciaDiariaSeccionOut(BaseModel):
    """Respuesta de consulta y registro diario por sección para el Auxiliar (RF19)."""

    seccion_id: str
    seccion_nombre: str
    fecha: date
    total_estudiantes: int
    registrados: int
    filas: list[FilaAsistenciaDiariaOut]


class ResolverJustificacionIn(BaseModel):
    """Decisión del Auxiliar sobre una solicitud de justificación (RF19, RF20)."""

    accion: Literal["aprobar", "rechazar"]
    respuesta: str | None = Field(default=None, max_length=500)


class JustificacionAuxiliarOut(BaseModel):
    """Detalle de una justificación vista y resuelta por el Auxiliar."""

    id: str
    incidencia_id: str
    estudiante_id: str
    estudiante_nombre: str
    fecha: str
    codigo_asistencia: CodigoAsistenciaRegistro
    motivo: str
    estado: Literal["en_revision", "aprobada", "rechazada"]
    respuesta: str | None = None


class ListaJustificacionesSeccionOut(BaseModel):
    """Listado de justificaciones asociadas a una sección."""

    seccion_id: str
    pendientes: int
    justificaciones: list[JustificacionAuxiliarOut]
