"""Repositorio SQLAlchemy de asistencia sobre PostgreSQL 16 (RF19, RF20, ADR-008).

No ejecuta commit(): la transacción la confirma la petición (Unit of Work).
"""

import calendar
import uuid
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import JustificacionAsistencia, RegistroAsistencia


class RepositorioAsistenciaBD:
    """Acceso a datos exclusivo de `registroAsistencia` y `justificacionAsistencia`."""

    def __init__(self, sesion: Session) -> None:
        self._sesion = sesion

    def listar_mes_estudiante(self, estudiante_id: uuid.UUID, anio: int, mes: int) -> list[RegistroAsistencia]:
        ultimo_dia = calendar.monthrange(anio, mes)[1]
        inicio = date(anio, mes, 1)
        fin = date(anio, mes, ultimo_dia)
        consulta = (
            select(RegistroAsistencia)
            .where(
                RegistroAsistencia.estudianteId == estudiante_id,
                RegistroAsistencia.fecha >= inicio,
                RegistroAsistencia.fecha <= fin,
            )
            .order_by(RegistroAsistencia.fecha.asc())
        )
        return list(self._sesion.scalars(consulta))

    def listar_justificaciones_por_registros(self, registro_ids: list[uuid.UUID]) -> list[JustificacionAsistencia]:
        if not registro_ids:
            return []
        consulta = select(JustificacionAsistencia).where(
            JustificacionAsistencia.registroAsistenciaId.in_(registro_ids)
        )
        return list(self._sesion.scalars(consulta))

    def obtener_registro(self, registro_id: uuid.UUID) -> RegistroAsistencia | None:
        return self._sesion.get(RegistroAsistencia, registro_id)

    def obtener_justificacion_por_registro(self, registro_id: uuid.UUID) -> JustificacionAsistencia | None:
        consulta = select(JustificacionAsistencia).where(
            JustificacionAsistencia.registroAsistenciaId == registro_id
        )
        return self._sesion.scalar(consulta)

    def crear_justificacion(
        self,
        *,
        registro_id: uuid.UUID,
        estudiante_id: uuid.UUID,
        solicitante_id: uuid.UUID,
        motivo: str,
    ) -> JustificacionAsistencia:
        justificacion = JustificacionAsistencia(
            registroAsistenciaId=registro_id,
            estudianteId=estudiante_id,
            solicitanteId=solicitante_id,
            motivo=motivo,
            estado="enRevision",
        )
        self._sesion.add(justificacion)
        self._sesion.flush()
        return justificacion

    def listar_seccion_fecha(self, seccion_id: uuid.UUID, fecha: date) -> list[RegistroAsistencia]:
        consulta = select(RegistroAsistencia).where(
            RegistroAsistencia.seccionId == seccion_id,
            RegistroAsistencia.fecha == fecha,
        )
        return list(self._sesion.scalars(consulta))

    def guardar_registro_diario(
        self,
        *,
        estudiante_id: uuid.UUID,
        seccion_id: uuid.UUID,
        fecha: date,
        codigo: str,
        registrado_por_id: uuid.UUID,
        observacion: str | None,
    ) -> RegistroAsistencia:
        existente = self._sesion.scalar(
            select(RegistroAsistencia).where(
                RegistroAsistencia.estudianteId == estudiante_id,
                RegistroAsistencia.fecha == fecha,
            )
        )
        if existente is not None:
            existente.seccionId = seccion_id
            existente.codigo = codigo
            existente.registradoPorId = registrado_por_id
            existente.observacion = observacion
            self._sesion.flush()
            return existente

        nuevo = RegistroAsistencia(
            estudianteId=estudiante_id,
            seccionId=seccion_id,
            fecha=fecha,
            codigo=codigo,
            registradoPorId=registrado_por_id,
            observacion=observacion,
        )
        self._sesion.add(nuevo)
        self._sesion.flush()
        return nuevo

    def listar_justificaciones_seccion(
        self, seccion_id: uuid.UUID
    ) -> list[tuple[JustificacionAsistencia, RegistroAsistencia]]:
        consulta = (
            select(JustificacionAsistencia, RegistroAsistencia)
            .join(RegistroAsistencia, RegistroAsistencia.id == JustificacionAsistencia.registroAsistenciaId)
            .where(RegistroAsistencia.seccionId == seccion_id)
            .order_by(RegistroAsistencia.fecha.desc())
        )
        return [(j, r) for j, r in self._sesion.execute(consulta).all()]

    def obtener_justificacion_con_registro(
        self, justificacion_id: uuid.UUID
    ) -> tuple[JustificacionAsistencia, RegistroAsistencia] | None:
        consulta = (
            select(JustificacionAsistencia, RegistroAsistencia)
            .join(RegistroAsistencia, RegistroAsistencia.id == JustificacionAsistencia.registroAsistenciaId)
            .where(JustificacionAsistencia.id == justificacion_id)
        )
        fila = self._sesion.execute(consulta).first()
        if fila is None:
            return None
        return fila[0], fila[1]

    def actualizar_resolucion_justificacion(
        self,
        *,
        justificacion_id: uuid.UUID,
        nuevo_estado: str,
        nuevo_codigo_registro: str,
        respuesta: str,
        resuelta_por_id: uuid.UUID,
        resuelta_en: datetime,
    ) -> tuple[JustificacionAsistencia, RegistroAsistencia]:
        par = self.obtener_justificacion_con_registro(justificacion_id)
        assert par is not None
        just, reg = par
        just.estado = nuevo_estado
        just.respuesta = respuesta
        just.resueltaPorId = resuelta_por_id
        just.resueltaEn = resuelta_en
        reg.codigo = nuevo_codigo_registro
        self._sesion.flush()
        return just, reg
