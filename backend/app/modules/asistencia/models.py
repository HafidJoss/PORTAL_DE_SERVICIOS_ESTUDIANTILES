"""Tablas del módulo asistencia: registro diario y justificaciones escritas (RF19, RF20)."""

import uuid
from datetime import date, datetime

from sqlalchemy import Date, DateTime, Enum, ForeignKey, Index, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, ConId, ConMarcasTiempo

ENUM_CODIGO_ASISTENCIA = Enum("p", "t", "f", "fj", "tj", "fe", name="enumCodigoAsistencia")
ENUM_ESTADO_JUSTIFICACION = Enum("enRevision", "aprobada", "rechazada", name="enumEstadoJustificacion")


class RegistroAsistencia(ConId, ConMarcasTiempo, Base):
    """Un registro por estudiante y día, hecho por el auxiliar (RF19)."""

    __tablename__ = "registroAsistencia"
    __table_args__ = (
        Index("ixAsistenciaEstudianteFecha", "estudianteId", "fecha", unique=True),
        Index("ixAsistenciaSeccionFecha", "seccionId", "fecha"),
    )

    estudianteId: Mapped[uuid.UUID] = mapped_column(ForeignKey("estudiante.id"))
    seccionId: Mapped[uuid.UUID] = mapped_column(ForeignKey("seccion.id"))
    fecha: Mapped[date] = mapped_column(Date)
    codigo: Mapped[str] = mapped_column(ENUM_CODIGO_ASISTENCIA)
    registradoPorId: Mapped[uuid.UUID] = mapped_column(ForeignKey("personal.id"))
    observacion: Mapped[str | None] = mapped_column(String(200))


class JustificacionAsistencia(ConId, ConMarcasTiempo, Base):
    """Solicitud escrita del apoderado, sin archivos adjuntos (RF20, RC08)."""

    __tablename__ = "justificacionAsistencia"

    registroAsistenciaId: Mapped[uuid.UUID] = mapped_column(ForeignKey("registroAsistencia.id"), index=True)
    estudianteId: Mapped[uuid.UUID] = mapped_column(ForeignKey("estudiante.id"), index=True)
    solicitanteId: Mapped[uuid.UUID] = mapped_column(ForeignKey("usuario.id"))
    motivo: Mapped[str] = mapped_column(Text)
    estado: Mapped[str] = mapped_column(ENUM_ESTADO_JUSTIFICACION, server_default=text("'enRevision'"))
    respuesta: Mapped[str | None] = mapped_column(Text)
    resueltaPorId: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("usuario.id"))
    resueltaEn: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
