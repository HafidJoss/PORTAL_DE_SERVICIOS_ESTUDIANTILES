"""Tablas del módulo identidad: cuentas, activación y aviso de privacidad (ADR-004, RF14, RF29)."""

import uuid
from datetime import date, datetime

from sqlalchemy import Date, DateTime, Enum, ForeignKey, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, ConId, ConMarcasTiempo

ENUM_ROL = Enum(
    "administrador",
    "direccion",
    "secretariaAcademica",
    "docente",
    "auxiliar",
    "apoderado",
    "estudiante",
    name="enumRol",
)
ENUM_ESTADO_CUENTA = Enum("pendiente", "activa", "bloqueada", name="enumEstadoCuenta")


class AvisoPrivacidad(ConId, Base):
    __tablename__ = "avisoPrivacidad"

    numeroVersion: Mapped[str] = mapped_column(String(20), unique=True)
    contenido: Mapped[str] = mapped_column(Text)
    vigenteDesde: Mapped[date] = mapped_column(Date)
    creadoEn: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"))


class Usuario(ConId, ConMarcasTiempo, Base):
    """Cuenta de acceso; el usuario es el documento de identidad (ADR-004)."""

    __tablename__ = "usuario"

    documento: Mapped[str] = mapped_column(String(12), unique=True)
    hashContrasena: Mapped[str | None] = mapped_column(String(255))
    rol: Mapped[str] = mapped_column(ENUM_ROL)
    estado: Mapped[str] = mapped_column(ENUM_ESTADO_CUENTA, server_default=text("'pendiente'"))
    versionSesion: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    intentosFallidos: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    bloqueadoHasta: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ultimoAcceso: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    avisoAceptadoId: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("avisoPrivacidad.id"))
    avisoAceptadoEn: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CodigoActivacion(ConId, Base):
    """Código de un solo uso para activar la cuenta; se guarda solo su hash."""

    __tablename__ = "codigoActivacion"

    usuarioId: Mapped[uuid.UUID] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    codigoHash: Mapped[str] = mapped_column(String(255))
    expiraEn: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    usadoEn: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    creadoEn: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"))
