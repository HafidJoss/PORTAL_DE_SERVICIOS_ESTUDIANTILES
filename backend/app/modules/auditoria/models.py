"""Bitácora append-only de cambios críticos (RF18, ADR-005, DA03)."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Index, String, Uuid, text
from sqlalchemy.dialects.postgresql import INET, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, ConId


class EventoAuditoria(ConId, Base):
    """Evento inalterable: el rol de la aplicación solo puede insertarlo y leerlo.

    `usuarioId` no lleva clave foránea: la bitácora guarda un snapshot del usuario y debe
    sobrevivir aunque la cuenta cambie.
    """

    __tablename__ = "eventoAuditoria"
    __table_args__ = (
        Index("ixAuditoriaOcurridoEnDesc", text('"ocurridoEn" DESC')),
        Index("ixAuditoriaTipoOcurridoEn", "tipo", "ocurridoEn"),
        Index("ixAuditoriaEntidadId", "entidad", "entidadId"),
    )

    ocurridoEn: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"))
    usuarioId: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    usuarioNombre: Mapped[str] = mapped_column(String(160))
    rol: Mapped[str] = mapped_column(String(40))
    tipo: Mapped[str] = mapped_column(String(40))
    entidad: Mapped[str] = mapped_column(String(80))
    entidadId: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    valorAnterior: Mapped[dict | None] = mapped_column(JSONB)
    valorNuevo: Mapped[dict | None] = mapped_column(JSONB)
    ipOrigen: Mapped[str | None] = mapped_column(INET)
