"""Base declarativa, convención de nombres camelCase y Unit of Work (ADR-007, ADR-010)."""

import uuid
from collections.abc import Iterator
from datetime import datetime
from functools import lru_cache

from sqlalchemy import DateTime, Engine, MetaData, create_engine, func, text
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from app.core.config import obtener_configuracion


def _pascal(nombre: str) -> str:
    return nombre[:1].upper() + nombre[1:]


def _tabla_pascal(restriccion, tabla) -> str:
    return _pascal(tabla.name)


def _columnas_pascal(restriccion, tabla) -> str:
    return "".join(_pascal(getattr(columna, "name", str(columna))) for columna in restriccion.columns)


CONVENCION_NOMBRES = {
    "tablaPascal": _tabla_pascal,
    "columnasPascal": _columnas_pascal,
    "pk": "pk%(tablaPascal)s",
    "fk": "fk%(tablaPascal)s%(columnasPascal)s",
    "uq": "uq%(tablaPascal)s%(columnasPascal)s",
    "ck": "ck%(tablaPascal)s%(constraint_name)s",
    "ix": "ix%(tablaPascal)s%(columnasPascal)s",
}


class Base(DeclarativeBase):
    """Base de todos los models.py; su metadata aplica la convención camelCase."""

    metadata = MetaData(naming_convention=CONVENCION_NOMBRES)


class ConId:
    """Clave primaria UUID no enumerable (DA02, Ley N.º 29733)."""

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )


class ConMarcasTiempo:
    """Marcas de creación y última actualización con zona horaria."""

    creadoEn: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    actualizadoEn: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


def crear_motor(url: str | None = None) -> Engine:
    """Motor con pool acotado para no agotar las conexiones de Cloud SQL (ADR-007)."""
    configuracion = obtener_configuracion()
    return create_engine(
        url or configuracion.url_aplicacion,
        pool_size=configuracion.db_pool_size,
        max_overflow=configuracion.db_max_overflow,
        pool_timeout=configuracion.db_pool_timeout,
        pool_pre_ping=True,
    )


@lru_cache
def _fabrica_sesiones() -> sessionmaker[Session]:
    return sessionmaker(bind=crear_motor(), expire_on_commit=False)


def obtener_sesion_bd() -> Iterator[Session]:
    """Dependencia de FastAPI: una transacción por petición con un único commit al final."""
    sesion = _fabrica_sesiones()()
    try:
        yield sesion
        sesion.commit()
    except Exception:
        sesion.rollback()
        raise
    finally:
        sesion.close()
