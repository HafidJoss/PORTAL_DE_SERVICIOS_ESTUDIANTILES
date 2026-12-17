"""Tablas del módulo institucion: año lectivo, trimestres, secciones, catálogo CNEB y solicitudes.

Requisitos: RF03–RF05, RF30, RF31.
"""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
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
from app.core.tipos_bd import ENUM_NIVEL_EDUCATIVO

ENUM_ESTADO_TRIMESTRE = Enum("aperturado", "enEvaluacion", "cierrePreliminar", "cerrado", name="enumEstadoTrimestre")
ENUM_TIPO_SOLICITUD = Enum("cuenta", "asignacion", "reapertura", "catalogo", name="enumTipoSolicitud")


class AnioLectivo(ConId, ConMarcasTiempo, Base):
    __tablename__ = "anioLectivo"
    __table_args__ = (
        CheckConstraint('"anio" BETWEEN 2020 AND 2100', name="AnioRango"),
        # Un solo año vigente a la vez, aunque dos aperturas lleguen juntas.
        Index("ixAnioLectivoVigente", "vigente", unique=True, postgresql_where=text('"vigente"')),
    )

    anio: Mapped[int] = mapped_column(SmallInteger, unique=True)
    fechaInicio: Mapped[date] = mapped_column(Date)
    fechaFin: Mapped[date] = mapped_column(Date)
    vigente: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))


class Trimestre(ConId, ConMarcasTiempo, Base):
    """Trimestre con su máquina de estados (RF05) y bloqueo optimista."""

    __tablename__ = "trimestre"
    __table_args__ = (
        UniqueConstraint("anioLectivoId", "numero"),
        CheckConstraint('"numero" BETWEEN 1 AND 3', name="NumeroRango"),
    )

    anioLectivoId: Mapped[uuid.UUID] = mapped_column(ForeignKey("anioLectivo.id"))
    numero: Mapped[int] = mapped_column(SmallInteger)
    nombre: Mapped[str] = mapped_column(String(40))
    fechaInicio: Mapped[date] = mapped_column(Date)
    fechaFin: Mapped[date] = mapped_column(Date)
    estado: Mapped[str] = mapped_column(ENUM_ESTADO_TRIMESTRE, server_default=text("'aperturado'"))
    libretaPublicada: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    libretaPublicadaEn: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reabierto: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    motivoReapertura: Mapped[str | None] = mapped_column(Text)
    documentoUgel: Mapped[str | None] = mapped_column(String(60))
    version: Mapped[int] = mapped_column(Integer, server_default=text("1"))


class Seccion(ConId, ConMarcasTiempo, Base):
    __tablename__ = "seccion"
    __table_args__ = (
        UniqueConstraint("anioLectivoId", "nivel", "grado", "letra"),
        CheckConstraint("\"letra\" ~ '^[A-P]$'", name="LetraValida"),
        CheckConstraint(
            '("nivel" = \'primaria\' AND "grado" BETWEEN 1 AND 6) OR '
            '("nivel" = \'secundaria\' AND "grado" BETWEEN 1 AND 5)',
            name="GradoSegunNivel",
        ),
    )

    anioLectivoId: Mapped[uuid.UUID] = mapped_column(ForeignKey("anioLectivo.id"))
    nivel: Mapped[str] = mapped_column(ENUM_NIVEL_EDUCATIVO)
    grado: Mapped[int] = mapped_column(SmallInteger)
    letra: Mapped[str] = mapped_column(String(1))
    tutorId: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("personal.id"))
    auxiliarId: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("personal.id"))


class Asignatura(ConId, ConMarcasTiempo, Base):
    __tablename__ = "asignatura"
    __table_args__ = (UniqueConstraint("nombre", "nivel"),)

    nombre: Mapped[str] = mapped_column(String(80))
    nivel: Mapped[str] = mapped_column(ENUM_NIVEL_EDUCATIVO)
    activa: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))


class Competencia(ConId, ConMarcasTiempo, Base):
    """Competencia CNEB; las transversales no tienen asignatura ni cuentan para la situación final."""

    __tablename__ = "competencia"
    __table_args__ = (
        CheckConstraint(
            '("esTransversal" AND "asignaturaId" IS NULL) OR (NOT "esTransversal" AND "asignaturaId" IS NOT NULL)',
            name="AsignaturaSegunTipo",
        ),
        UniqueConstraint("asignaturaId", "codigo"),
        Index("ixCompetenciaTransversalCodigo", "codigo", unique=True, postgresql_where=text('"esTransversal"')),
    )

    asignaturaId: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("asignatura.id"), index=True)
    codigo: Mapped[str] = mapped_column(String(10))
    nombre: Mapped[str] = mapped_column(String(255))
    esTransversal: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    orden: Mapped[int] = mapped_column(SmallInteger, server_default=text("1"))


class Capacidad(ConId, ConMarcasTiempo, Base):
    __tablename__ = "capacidad"
    __table_args__ = (UniqueConstraint("competenciaId", "nombre"),)

    competenciaId: Mapped[uuid.UUID] = mapped_column(ForeignKey("competencia.id"), index=True)
    nombre: Mapped[str] = mapped_column(String(255))
    orden: Mapped[int] = mapped_column(SmallInteger, server_default=text("1"))


class AsignacionDocente(ConId, ConMarcasTiempo, Base):
    """Docente titular y suplente por sección y asignatura (RF04)."""

    __tablename__ = "asignacionDocente"
    __table_args__ = (UniqueConstraint("seccionId", "asignaturaId"),)

    seccionId: Mapped[uuid.UUID] = mapped_column(ForeignKey("seccion.id"))
    asignaturaId: Mapped[uuid.UUID] = mapped_column(ForeignKey("asignatura.id"))
    titularId: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("personal.id"), index=True)
    suplenteId: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("personal.id"))


class SolicitudOperativa(ConId, ConMarcasTiempo, Base):
    """Bandeja operativa del Administrador (RF31, HU17)."""

    __tablename__ = "solicitudOperativa"
    __table_args__ = (Index("ixSolicitudAtendidaCreadoEn", "atendida", "creadoEn"),)

    tipo: Mapped[str] = mapped_column(ENUM_TIPO_SOLICITUD)
    remitenteId: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("usuario.id"))
    remitenteNombre: Mapped[str] = mapped_column(String(160))
    asunto: Mapped[str] = mapped_column(String(200))
    detalle: Mapped[str] = mapped_column(Text)
    rutaDestino: Mapped[str | None] = mapped_column(String(200))
    leida: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    atendida: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    atendidaEn: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    atendidaPorId: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("usuario.id"))
