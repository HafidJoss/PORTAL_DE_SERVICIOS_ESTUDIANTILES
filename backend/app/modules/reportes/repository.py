"""Repositorio SQLAlchemy de reportes sobre PostgreSQL 16 (`libreta`, `exportacionDocumento`).

No ejecuta commit(): la transacción la confirma la petición (Unit of Work).
"""

import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import ExportacionDocumento, Libreta


class RepositorioReportesBD:
    """Acceso a datos exclusivo de `libreta` y `exportacionDocumento`."""

    def __init__(self, sesion: Session) -> None:
        self._sesion = sesion

    def obtener_libreta(self, estudiante_id: uuid.UUID, trimestre_id: uuid.UUID) -> Libreta | None:
        return self._sesion.scalar(
            select(Libreta).where(Libreta.estudianteId == estudiante_id, Libreta.trimestreId == trimestre_id)
        )

    def listar_libretas_estudiante(self, estudiante_id: uuid.UUID) -> list[Libreta]:
        return list(self._sesion.scalars(select(Libreta).where(Libreta.estudianteId == estudiante_id)))

    def guardar_libreta(
        self,
        *,
        estudiante_id: uuid.UUID,
        trimestre_id: uuid.UUID,
        seccion_id: uuid.UUID,
        estado: str,
        ruta_storage_uuid: uuid.UUID,
        clave_idempotencia: str,
        generada_en: datetime,
        publicada_en: datetime | None = None,
    ) -> Libreta:
        existente = self.obtener_libreta(estudiante_id, trimestre_id)
        if existente is None:
            lib = Libreta(
                estudianteId=estudiante_id,
                trimestreId=trimestre_id,
                seccionId=seccion_id,
                estado=estado,
                rutaStorageUuid=ruta_storage_uuid,
                claveIdempotencia=clave_idempotencia,
                generadaEn=generada_en,
                publicadaEn=publicada_en,
            )
            self._sesion.add(lib)
            self._sesion.flush()
            return lib
        existente.seccionId = seccion_id
        existente.estado = estado
        existente.rutaStorageUuid = ruta_storage_uuid
        existente.claveIdempotencia = clave_idempotencia
        existente.generadaEn = generada_en
        existente.publicadaEn = publicada_en
        self._sesion.flush()
        return existente

    def obtener_exportacion_por_clave(self, clave_idempotencia: str) -> ExportacionDocumento | None:
        return self._sesion.scalar(
            select(ExportacionDocumento).where(ExportacionDocumento.claveIdempotencia == clave_idempotencia)
        )

    def guardar_exportacion(
        self,
        *,
        seccion_id: uuid.UUID,
        trimestre_id: uuid.UUID,
        solicitado_por_id: uuid.UUID,
        formato: str,
        estado: str,
        ruta_storage_uuid: uuid.UUID,
        clave_idempotencia: str,
        generado_en: datetime,
    ) -> ExportacionDocumento:
        existente = self.obtener_exportacion_por_clave(clave_idempotencia)
        if existente is not None:
            return existente
        exp = ExportacionDocumento(
            seccionId=seccion_id,
            trimestreId=trimestre_id,
            solicitadoPorId=solicitado_por_id,
            formato=formato,
            estado=estado,
            rutaStorageUuid=ruta_storage_uuid,
            claveIdempotencia=clave_idempotencia,
            generadoEn=generado_en,
        )
        self._sesion.add(exp)
        self._sesion.flush()
        return exp
