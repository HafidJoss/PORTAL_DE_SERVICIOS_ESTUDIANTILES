"""Tablas del módulo reportes: libretas y exportaciones SIAGIE idempotentes (RF15, RF16, RF27, ADR-002, ADR-003)."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, String, UniqueConstraint, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, ConId, ConMarcasTiempo

ENUM_ESTADO_DOCUMENTO = Enum("pendiente", "generado", "publicado", "fallido", name="enumEstadoDocumento")
ENUM_FORMATO_EXPORTACION = Enum("excelSiagie", "actaPreliminar", name="enumFormatoExportacion")


class Libreta(ConId, ConMarcasTiempo, Base):
    """Libreta PDF por estudiante y trimestre; el archivo vive en Cloud Storage con nombre UUID."""

    __tablename__ = "libreta"
    __table_args__ = (UniqueConstraint("estudianteId", "trimestreId"),)

    estudianteId: Mapped[uuid.UUID] = mapped_column(ForeignKey("estudiante.id"))
    trimestreId: Mapped[uuid.UUID] = mapped_column(ForeignKey("trimestre.id"))
    seccionId: Mapped[uuid.UUID] = mapped_column(ForeignKey("seccion.id"), index=True)
    estado: Mapped[str] = mapped_column(ENUM_ESTADO_DOCUMENTO, server_default=text("'pendiente'"))
    rutaStorageUuid: Mapped[uuid.UUID | None] = mapped_column(Uuid, unique=True)
    claveIdempotencia: Mapped[str] = mapped_column(String(120), unique=True)
    generadaEn: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    publicadaEn: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ExportacionDocumento(ConId, ConMarcasTiempo, Base):
    """Excel SIAGIE o acta preliminar por sección y trimestre (RC06)."""

    __tablename__ = "exportacionDocumento"

    seccionId: Mapped[uuid.UUID] = mapped_column(ForeignKey("seccion.id"), index=True)
    trimestreId: Mapped[uuid.UUID] = mapped_column(ForeignKey("trimestre.id"))
    solicitadoPorId: Mapped[uuid.UUID] = mapped_column(ForeignKey("usuario.id"))
    formato: Mapped[str] = mapped_column(ENUM_FORMATO_EXPORTACION)
    estado: Mapped[str] = mapped_column(ENUM_ESTADO_DOCUMENTO, server_default=text("'pendiente'"))
    rutaStorageUuid: Mapped[uuid.UUID | None] = mapped_column(Uuid, unique=True)
    claveIdempotencia: Mapped[str] = mapped_column(String(120), unique=True)
    generadoEn: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
