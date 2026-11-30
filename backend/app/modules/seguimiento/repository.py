"""Único repositorio del módulo seguimiento: lectura y upsert atómico sobre `ultimaVisita` (ADR-006, RF26).

No ejecuta commit(): la transacción la confirma la petición (Unit of Work).
"""

import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from .models import UltimaVisita


class RepositorioSeguimientoBD:
    """Acceso a datos exclusivo de la tabla `ultimaVisita`."""

    def __init__(self, sesion: Session) -> None:
        self._sesion = sesion

    def obtener_ultima_visita(self, usuario_id: uuid.UUID, estudiante_id: uuid.UUID) -> datetime | None:
        return self._sesion.scalar(
            select(UltimaVisita.visitadoEn).where(
                UltimaVisita.usuarioId == usuario_id,
                UltimaVisita.estudianteId == estudiante_id,
            )
        )

    def registrar_ultima_visita(
        self, usuario_id: uuid.UUID, estudiante_id: uuid.UUID, ahora: datetime
    ) -> datetime:
        """Upsert atómico `ON CONFLICT (usuarioId, estudianteId) DO UPDATE SET visitadoEn = :ahora`."""
        sentencia = (
            pg_insert(UltimaVisita)
            .values(usuarioId=usuario_id, estudianteId=estudiante_id, visitadoEn=ahora)
            .on_conflict_do_update(
                index_elements=["usuarioId", "estudianteId"],
                set_={"visitadoEn": ahora},
            )
        )
        self._sesion.execute(sentencia)
        self._sesion.flush()
        return ahora
