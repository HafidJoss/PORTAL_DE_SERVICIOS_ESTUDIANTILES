"""Tablas del módulo personas: datos personales, estudiantes, personal y vínculo apoderado (RF01, RF21, DA05)."""

import uuid
from datetime import date, datetime

from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, Enum, ForeignKey, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, ConId, ConMarcasTiempo

ENUM_CARGO_PERSONAL = Enum(
    "administrador",
    "direccion",
    "secretariaAcademica",
    "docente",
    "auxiliar",
    name="enumCargoPersonal",
)


class Persona(ConId, ConMarcasTiempo, Base):
    __tablename__ = "persona"

    usuarioId: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("usuario.id"), unique=True)
    documento: Mapped[str] = mapped_column(String(12), unique=True)
    nombres: Mapped[str] = mapped_column(String(120))
    apellidos: Mapped[str] = mapped_column(String(120))
    telefono: Mapped[str | None] = mapped_column(String(20))
    correo: Mapped[str | None] = mapped_column(String(160))


class Estudiante(ConId, ConMarcasTiempo, Base):
    __tablename__ = "estudiante"
    __table_args__ = (CheckConstraint("\"codigoSiagie\" ~ '^[0-9]{14}$'", name="CodigoSiagieFormato"),)

    personaId: Mapped[uuid.UUID] = mapped_column(ForeignKey("persona.id"), unique=True)
    codigoSiagie: Mapped[str] = mapped_column(String(14), unique=True)
    fechaNacimiento: Mapped[date | None] = mapped_column(Date)


class Personal(ConId, ConMarcasTiempo, Base):
    __tablename__ = "personal"

    personaId: Mapped[uuid.UUID] = mapped_column(ForeignKey("persona.id"), unique=True)
    cargo: Mapped[str] = mapped_column(ENUM_CARGO_PERSONAL)
    activo: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))


class VinculoApoderado(ConId, Base):
    """Relación N:M apoderado–estudiante que protege la vista multi-hijo (DA05)."""

    __tablename__ = "vinculoApoderado"
    __table_args__ = (
        Index("ixVinculoApoderado", "apoderadoId", "estudianteId", unique=True),
        Index("ixVinculoEstudiante", "estudianteId"),
    )

    apoderadoId: Mapped[uuid.UUID] = mapped_column(ForeignKey("persona.id"))
    estudianteId: Mapped[uuid.UUID] = mapped_column(ForeignKey("estudiante.id"))
    parentesco: Mapped[str | None] = mapped_column(String(40))
    esPrincipal: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    creadoEn: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"))
