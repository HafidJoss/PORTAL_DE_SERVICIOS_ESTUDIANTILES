"""Tablas del módulo evaluacion: seguimiento diario, nivel del trimestre, situación final y mensajes.

Requisitos: RF06–RF08, RF22–RF25, RF28.
"""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, ConId, ConMarcasTiempo

ENUM_NIVEL_LOGRO = Enum("ad", "a", "b", "c", name="enumNivelLogro")
ENUM_ESTADO_PUBLICACION = Enum("borrador", "publicada", name="enumEstadoPublicacion")
ENUM_TIPO_ACTIVIDAD = Enum("trabajo", "sesionClase", name="enumTipoActividad")
ENUM_ESTADO_RESULTADO = Enum("pendiente", "entregado", "calificado", name="enumEstadoResultado")
ENUM_SITUACION_FINAL = Enum("pro", "per", "rr", name="enumSituacionFinal")
ENUM_TIPO_OBSERVACION = Enum("positiva", "porMejorar", name="enumTipoObservacion")
ENUM_TIPO_MENSAJE = Enum(
    "tarea",
    "recordatorio",
    "observacionPositiva",
    "observacionPorMejorar",
    "aviso",
    name="enumTipoMensaje",
)


class Actividad(ConId, ConMarcasTiempo, Base):
    """Trabajo, evaluación o sesión de clase del seguimiento diario."""

    __tablename__ = "actividad"
    __table_args__ = (Index("ixActividadSeccionTrimestreEstado", "seccionId", "trimestreId", "estado"),)

    seccionId: Mapped[uuid.UUID] = mapped_column(ForeignKey("seccion.id"))
    asignaturaId: Mapped[uuid.UUID] = mapped_column(ForeignKey("asignatura.id"))
    trimestreId: Mapped[uuid.UUID] = mapped_column(ForeignKey("trimestre.id"))
    docenteId: Mapped[uuid.UUID] = mapped_column(ForeignKey("personal.id"), index=True)
    competenciaId: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("competencia.id"))
    tipo: Mapped[str] = mapped_column(ENUM_TIPO_ACTIVIDAD)
    titulo: Mapped[str] = mapped_column(String(200))
    descripcion: Mapped[str | None] = mapped_column(Text)
    fechaActividad: Mapped[date] = mapped_column(Date)
    fechaEntrega: Mapped[date | None] = mapped_column(Date)
    estado: Mapped[str] = mapped_column(ENUM_ESTADO_PUBLICACION, server_default=text("'borrador'"))
    publicadaEn: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CriterioSesion(ConId, Base):
    """Criterio de una sesión de clase, asociado opcionalmente a una capacidad."""

    __tablename__ = "criterioSesion"

    actividadId: Mapped[uuid.UUID] = mapped_column(ForeignKey("actividad.id", ondelete="CASCADE"), index=True)
    capacidadId: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("capacidad.id"))
    descripcion: Mapped[str] = mapped_column(String(255))
    orden: Mapped[int] = mapped_column(SmallInteger, server_default=text("1"))


class ResultadoActividad(ConId, ConMarcasTiempo, Base):
    """Resultado de un estudiante en una actividad, con bloqueo optimista."""

    __tablename__ = "resultadoActividad"
    __table_args__ = (
        UniqueConstraint("actividadId", "estudianteId"),
        Index("ixResultadoEstudianteEstado", "estudianteId", "estado"),
    )

    actividadId: Mapped[uuid.UUID] = mapped_column(ForeignKey("actividad.id"))
    estudianteId: Mapped[uuid.UUID] = mapped_column(ForeignKey("estudiante.id"))
    estado: Mapped[str] = mapped_column(ENUM_ESTADO_RESULTADO, server_default=text("'pendiente'"))
    nivel: Mapped[str | None] = mapped_column(ENUM_NIVEL_LOGRO)
    comentario: Mapped[str | None] = mapped_column(Text)
    calificadoEn: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    version: Mapped[int] = mapped_column(Integer, server_default=text("1"))


class CalificacionCriterio(ConId, ConMarcasTiempo, Base):
    """Nivel por criterio que alimenta la nota del día por mediana."""

    __tablename__ = "calificacionCriterio"
    __table_args__ = (UniqueConstraint("resultadoActividadId", "criterioSesionId"),)

    resultadoActividadId: Mapped[uuid.UUID] = mapped_column(ForeignKey("resultadoActividad.id", ondelete="CASCADE"))
    criterioSesionId: Mapped[uuid.UUID] = mapped_column(ForeignKey("criterioSesion.id"))
    nivel: Mapped[str] = mapped_column(ENUM_NIVEL_LOGRO)


class NivelTrimestre(ConId, ConMarcasTiempo, Base):
    """Nivel oficial de la competencia en el trimestre: sugerido por mediana, confirmado por el docente."""

    __tablename__ = "nivelTrimestre"
    __table_args__ = (
        UniqueConstraint("estudianteId", "competenciaId", "trimestreId"),
        Index("ixNivelTrimestreEstudianteTrimestre", "estudianteId", "trimestreId"),
    )

    estudianteId: Mapped[uuid.UUID] = mapped_column(ForeignKey("estudiante.id"))
    competenciaId: Mapped[uuid.UUID] = mapped_column(ForeignKey("competencia.id"))
    trimestreId: Mapped[uuid.UUID] = mapped_column(ForeignKey("trimestre.id"))
    seccionId: Mapped[uuid.UUID] = mapped_column(ForeignKey("seccion.id"), index=True)
    nivelSugerido: Mapped[str | None] = mapped_column(ENUM_NIVEL_LOGRO)
    nivel: Mapped[str | None] = mapped_column(ENUM_NIVEL_LOGRO)
    conclusionDescriptiva: Mapped[str | None] = mapped_column(Text)
    estado: Mapped[str] = mapped_column(ENUM_ESTADO_PUBLICACION, server_default=text("'borrador'"))
    confirmadoPorId: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("personal.id"))
    confirmadoEn: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    version: Mapped[int] = mapped_column(Integer, server_default=text("1"))


class SituacionFinal(ConId, ConMarcasTiempo, Base):
    """Único dato calculado que se guarda: la situación final anual (RF28, ADR-006)."""

    __tablename__ = "situacionFinal"
    __table_args__ = (UniqueConstraint("estudianteId", "anioLectivoId"),)

    estudianteId: Mapped[uuid.UUID] = mapped_column(ForeignKey("estudiante.id"))
    anioLectivoId: Mapped[uuid.UUID] = mapped_column(ForeignKey("anioLectivo.id"))
    codigo: Mapped[str] = mapped_column(ENUM_SITUACION_FINAL)
    observacion: Mapped[str | None] = mapped_column(Text)
    esManual: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    decididaPorId: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("usuario.id"))
    calculadaEn: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"))


class Observacion(ConId, ConMarcasTiempo, Base):
    __tablename__ = "observacion"
    __table_args__ = (Index("ixObservacionEstudianteTrimestre", "estudianteId", "trimestreId"),)

    estudianteId: Mapped[uuid.UUID] = mapped_column(ForeignKey("estudiante.id"))
    seccionId: Mapped[uuid.UUID] = mapped_column(ForeignKey("seccion.id"))
    trimestreId: Mapped[uuid.UUID] = mapped_column(ForeignKey("trimestre.id"))
    docenteId: Mapped[uuid.UUID] = mapped_column(ForeignKey("personal.id"))
    tipo: Mapped[str] = mapped_column(ENUM_TIPO_OBSERVACION)
    descripcion: Mapped[str] = mapped_column(Text)
    estado: Mapped[str] = mapped_column(ENUM_ESTADO_PUBLICACION, server_default=text("'borrador'"))
    publicadaEn: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Mensaje(ConId, ConMarcasTiempo, Base):
    """Hilo de mensajes a la sección o a la familia de un estudiante, sin adjuntos (RC08)."""

    __tablename__ = "mensaje"
    __table_args__ = (Index("ixMensajeSeccionCreadoEn", "seccionId", "creadoEn"),)

    seccionId: Mapped[uuid.UUID] = mapped_column(ForeignKey("seccion.id"))
    autorId: Mapped[uuid.UUID] = mapped_column(ForeignKey("usuario.id"))
    estudianteId: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("estudiante.id"), index=True)
    tipo: Mapped[str] = mapped_column(ENUM_TIPO_MENSAJE)
    asunto: Mapped[str] = mapped_column(String(200))
    cuerpo: Mapped[str] = mapped_column(Text)
    estado: Mapped[str] = mapped_column(ENUM_ESTADO_PUBLICACION, server_default=text("'borrador'"))
    publicadoEn: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RespuestaMensaje(ConId, Base):
    __tablename__ = "respuestaMensaje"

    mensajeId: Mapped[uuid.UUID] = mapped_column(ForeignKey("mensaje.id", ondelete="CASCADE"), index=True)
    autorId: Mapped[uuid.UUID] = mapped_column(ForeignKey("usuario.id"))
    cuerpo: Mapped[str] = mapped_column(Text)
    creadoEn: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"))


class LecturaMensaje(ConId, Base):
    """Confirmación de lectura por usuario."""

    __tablename__ = "lecturaMensaje"
    __table_args__ = (UniqueConstraint("mensajeId", "usuarioId"),)

    mensajeId: Mapped[uuid.UUID] = mapped_column(ForeignKey("mensaje.id", ondelete="CASCADE"))
    usuarioId: Mapped[uuid.UUID] = mapped_column(ForeignKey("usuario.id"))
    leidoEn: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"))
