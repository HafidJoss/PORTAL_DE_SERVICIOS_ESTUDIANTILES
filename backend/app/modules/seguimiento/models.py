"""Única tabla propia de seguimiento: la marca de última visita (ADR-006, RF26)."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, ConId


class UltimaVisita(ConId, Base):
    """Marca desde la que se cuentan las novedades sin ver de cada usuario por estudiante."""

    __tablename__ = "ultimaVisita"
    __table_args__ = (UniqueConstraint("usuarioId", "estudianteId"),)

    usuarioId: Mapped[uuid.UUID] = mapped_column(ForeignKey("usuario.id"))
    estudianteId: Mapped[uuid.UUID] = mapped_column(ForeignKey("estudiante.id"))
    visitadoEn: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"))
