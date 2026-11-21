"""Tabla del módulo matriculas: nómina por año y pool sin sección (RF21, HU13)."""

import uuid

from sqlalchemy import Enum, ForeignKey, Index, SmallInteger, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, ConId, ConMarcasTiempo
from app.core.tipos_bd import ENUM_NIVEL_EDUCATIVO

ENUM_ESTADO_MATRICULA = Enum("activo", "retirado", "trasladado", name="enumEstadoMatricula")


class Matricula(ConId, ConMarcasTiempo, Base):
    """Estudiante cargado desde la nómina SIAGIE; sin sección mientras está en el pool."""

    __tablename__ = "matricula"
    __table_args__ = (
        UniqueConstraint("estudianteId", "anioLectivoId"),
        Index("ixMatriculaSeccionEstado", "seccionId", "estado"),
        Index(
            "ixMatriculaPool",
            "anioLectivoId",
            "nivel",
            "grado",
            postgresql_where=text('"seccionId" IS NULL'),
        ),
    )

    estudianteId: Mapped[uuid.UUID] = mapped_column(ForeignKey("estudiante.id"))
    anioLectivoId: Mapped[uuid.UUID] = mapped_column(ForeignKey("anioLectivo.id"))
    seccionId: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("seccion.id"))
    nivel: Mapped[str] = mapped_column(ENUM_NIVEL_EDUCATIVO)
    grado: Mapped[int] = mapped_column(SmallInteger)
    estado: Mapped[str] = mapped_column(ENUM_ESTADO_MATRICULA, server_default=text("'activo'"))
    observacion: Mapped[str | None] = mapped_column(String(200))
