"""Repositorio SQLAlchemy del módulo de evaluación sobre PostgreSQL 16 (RF05–RF08, RF22–RF28, ADR-008).

No ejecuta commit(): la transacción la confirma la petición (Unit of Work).
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from .models import (
    Actividad,
    CalificacionCriterio,
    CriterioSesion,
    LecturaMensaje,
    Mensaje,
    NivelTrimestre,
    Observacion,
    RespuestaMensaje,
    ResultadoActividad,
    SituacionFinal,
)


class RepositorioEvaluacionBD:
    """Acceso a datos exclusivo de las tablas del módulo de evaluación."""

    def __init__(self, sesion: Session) -> None:
        self._sesion = sesion

    # --- Actividades y criterios K1..K4 ---------------------------------------------------------

    def listar_actividades_seccion(
        self, seccion_id: uuid.UUID, trimestre_id: uuid.UUID | None = None
    ) -> list[Actividad]:
        consulta = select(Actividad).where(Actividad.seccionId == seccion_id)
        if trimestre_id is not None:
            consulta = consulta.where(Actividad.trimestreId == trimestre_id)
        return list(self._sesion.scalars(consulta.order_by(Actividad.fechaActividad.desc(), Actividad.creadoEn.desc())))

    def obtener_actividad(self, actividad_id: uuid.UUID) -> Actividad | None:
        return self._sesion.get(Actividad, actividad_id)

    def crear_actividad(self, **datos: Any) -> Actividad:
        actividad = Actividad(**datos)
        self._sesion.add(actividad)
        self._sesion.flush()
        return actividad

    def publicar_actividad(self, actividad_id: uuid.UUID, ahora: datetime) -> Actividad | None:
        actividad = self._sesion.get(Actividad, actividad_id)
        if actividad is None:
            return None
        actividad.estado = "publicada"
        actividad.publicadaEn = ahora
        self._sesion.flush()
        return actividad

    def crear_criterios_sesion(
        self, actividad_id: uuid.UUID, criterios: list[tuple[str, uuid.UUID | None]]
    ) -> list[CriterioSesion]:
        filas = [
            CriterioSesion(actividadId=actividad_id, descripcion=desc, capacidadId=cap_id, orden=i + 1)
            for i, (desc, cap_id) in enumerate(criterios)
        ]
        self._sesion.add_all(filas)
        self._sesion.flush()
        return filas

    def listar_criterios_por_actividades(self, actividad_ids: list[uuid.UUID]) -> list[CriterioSesion]:
        if not actividad_ids:
            return []
        return list(
            self._sesion.scalars(
                select(CriterioSesion)
                .where(CriterioSesion.actividadId.in_(actividad_ids))
                .order_by(CriterioSesion.orden.asc())
            )
        )

    # --- Resultados de actividad y calificaciones por criterio ----------------------------------

    def listar_resultados_por_actividades(self, actividad_ids: list[uuid.UUID]) -> list[ResultadoActividad]:
        if not actividad_ids:
            return []
        return list(
            self._sesion.scalars(
                select(ResultadoActividad).where(ResultadoActividad.actividadId.in_(actividad_ids))
            )
        )

    def listar_resultados_estudiante(self, estudiante_id: uuid.UUID) -> list[ResultadoActividad]:
        return list(
            self._sesion.scalars(
                select(ResultadoActividad).where(ResultadoActividad.estudianteId == estudiante_id)
            )
        )

    def obtener_resultado(self, resultado_id: uuid.UUID) -> ResultadoActividad | None:
        return self._sesion.get(ResultadoActividad, resultado_id)

    def obtener_resultado_por_actividad_estudiante(
        self, actividad_id: uuid.UUID, estudiante_id: uuid.UUID
    ) -> ResultadoActividad | None:
        return self._sesion.scalar(
            select(ResultadoActividad).where(
                ResultadoActividad.actividadId == actividad_id,
                ResultadoActividad.estudianteId == estudiante_id,
            )
        )

    def guardar_resultado_actividad(
        self,
        *,
        actividad_id: uuid.UUID,
        estudiante_id: uuid.UUID,
        estado: str,
        nivel: str | None,
        comentario: str | None,
        calificado_en: datetime | None,
        version_esperada: int | None = None,
    ) -> ResultadoActividad:
        existente = self.obtener_resultado_por_actividad_estudiante(actividad_id, estudiante_id)
        if existente is None:
            nuevo = ResultadoActividad(
                actividadId=actividad_id,
                estudianteId=estudiante_id,
                estado=estado,
                nivel=nivel,
                comentario=comentario,
                calificadoEn=calificado_en,
            )
            self._sesion.add(nuevo)
            self._sesion.flush()
            return nuevo

        version_objetivo = version_esperada if version_esperada is not None else existente.version
        res = self._sesion.execute(
            update(ResultadoActividad)
            .where(ResultadoActividad.id == existente.id, ResultadoActividad.version == version_objetivo)
            .values(
                estado=estado,
                nivel=nivel,
                comentario=comentario,
                calificadoEn=calificado_en,
                version=ResultadoActividad.version + 1,
            )
        )
        self._sesion.flush()
        if int(res.rowcount or 0) == 0:
            from .exceptions import ConflictoVersionError

            raise ConflictoVersionError("El resultado de actividad fue modificado concurrentemente.")
        self._sesion.refresh(existente)
        return existente

    def actualizar_resultado_optimista(
        self,
        resultado_id: uuid.UUID,
        version_esperada: int,
        *,
        nivel: str,
        comentario: str | None,
        calificado_en: datetime,
    ) -> ResultadoActividad | None:
        """Actualización atómica con bloqueo optimista `WHERE id = :id AND version = :version_esperada`."""
        res = self._sesion.execute(
            update(ResultadoActividad)
            .where(ResultadoActividad.id == resultado_id, ResultadoActividad.version == version_esperada)
            .values(
                estado="calificado",
                nivel=nivel,
                comentario=comentario,
                calificadoEn=calificado_en,
                version=ResultadoActividad.version + 1,
            )
        )
        self._sesion.flush()
        if int(res.rowcount or 0) == 0:
            return None
        actualizado = self._sesion.get(ResultadoActividad, resultado_id)
        if actualizado is not None:
            self._sesion.refresh(actualizado)
        return actualizado

    def guardar_calificaciones_criterio(self, resultado_id: uuid.UUID, pares: list[tuple[uuid.UUID, str]]) -> None:
        existentes = {
            c.criterioSesionId: c
            for c in self._sesion.scalars(
                select(CalificacionCriterio).where(CalificacionCriterio.resultadoActividadId == resultado_id)
            )
        }
        for crit_id, nivel in pares:
            actual = existentes.get(crit_id)
            if actual is None:
                self._sesion.add(
                    CalificacionCriterio(resultadoActividadId=resultado_id, criterioSesionId=crit_id, nivel=nivel)
                )
            else:
                actual.nivel = nivel
        self._sesion.flush()

    def listar_calificaciones_criterio_por_resultados(
        self, resultado_ids: list[uuid.UUID]
    ) -> list[CalificacionCriterio]:
        if not resultado_ids:
            return []
        return list(
            self._sesion.scalars(
                select(CalificacionCriterio).where(CalificacionCriterio.resultadoActividadId.in_(resultado_ids))
            )
        )

    # --- Niveles trimestrales y situación final anual -------------------------------------------

    def listar_niveles_seccion_trimestre(
        self, seccion_id: uuid.UUID, trimestre_id: uuid.UUID
    ) -> list[NivelTrimestre]:
        return list(
            self._sesion.scalars(
                select(NivelTrimestre).where(
                    NivelTrimestre.seccionId == seccion_id,
                    NivelTrimestre.trimestreId == trimestre_id,
                )
            )
        )

    def listar_niveles_estudiante(
        self, estudiante_id: uuid.UUID, trimestre_ids: list[uuid.UUID]
    ) -> list[NivelTrimestre]:
        if not trimestre_ids:
            return []
        return list(
            self._sesion.scalars(
                select(NivelTrimestre).where(
                    NivelTrimestre.estudianteId == estudiante_id,
                    NivelTrimestre.trimestreId.in_(trimestre_ids),
                )
            )
        )

    def listar_niveles_trimestre(self, trimestre_id: uuid.UUID) -> list[NivelTrimestre]:
        return list(
            self._sesion.scalars(select(NivelTrimestre).where(NivelTrimestre.trimestreId == trimestre_id))
        )

    def obtener_nivel_trimestre(self, nivel_id: uuid.UUID) -> NivelTrimestre | None:
        return self._sesion.get(NivelTrimestre, nivel_id)

    def obtener_nivel_por_clave(
        self, estudiante_id: uuid.UUID, competencia_id: uuid.UUID, trimestre_id: uuid.UUID
    ) -> NivelTrimestre | None:
        return self._sesion.scalar(
            select(NivelTrimestre).where(
                NivelTrimestre.estudianteId == estudiante_id,
                NivelTrimestre.competenciaId == competencia_id,
                NivelTrimestre.trimestreId == trimestre_id,
            )
        )

    def guardar_nivel_trimestre(
        self,
        *,
        estudiante_id: uuid.UUID,
        competencia_id: uuid.UUID,
        trimestre_id: uuid.UUID,
        seccion_id: uuid.UUID,
        nivel_sugerido: str | None,
        nivel: str | None,
        conclusion: str | None,
        estado: str,
        confirmado_por_id: uuid.UUID | None,
        confirmado_en: datetime | None,
        version_esperada: int | None = None,
    ) -> NivelTrimestre:
        existente = self.obtener_nivel_por_clave(estudiante_id, competencia_id, trimestre_id)
        if existente is None:
            nuevo = NivelTrimestre(
                estudianteId=estudiante_id,
                competenciaId=competencia_id,
                trimestreId=trimestre_id,
                seccionId=seccion_id,
                nivelSugerido=nivel_sugerido,
                nivel=nivel,
                conclusionDescriptiva=conclusion,
                estado=estado,
                confirmadoPorId=confirmado_por_id,
                confirmadoEn=confirmado_en,
            )
            self._sesion.add(nuevo)
            self._sesion.flush()
            return nuevo

        version_objetivo = version_esperada if version_esperada is not None else existente.version
        res = self._sesion.execute(
            update(NivelTrimestre)
            .where(NivelTrimestre.id == existente.id, NivelTrimestre.version == version_objetivo)
            .values(
                nivelSugerido=nivel_sugerido,
                nivel=nivel,
                conclusionDescriptiva=conclusion,
                estado=estado,
                confirmadoPorId=confirmado_por_id,
                confirmadoEn=confirmado_en,
                version=NivelTrimestre.version + 1,
            )
        )
        self._sesion.flush()
        if int(res.rowcount or 0) == 0:
            from .exceptions import ConflictoVersionError

            raise ConflictoVersionError("El nivel trimestral fue modificado concurrentemente.")
        self._sesion.refresh(existente)
        return existente

    def actualizar_nivel_optimista(
        self,
        nivel_id: uuid.UUID,
        version_esperada: int,
        *,
        nivel: str,
        conclusion: str | None,
        estado: str,
        confirmado_por_id: uuid.UUID | None,
        confirmado_en: datetime | None,
    ) -> NivelTrimestre | None:
        """Actualización atómica con bloqueo optimista `WHERE id = :id AND version = :version_esperada`."""
        res = self._sesion.execute(
            update(NivelTrimestre)
            .where(NivelTrimestre.id == nivel_id, NivelTrimestre.version == version_esperada)
            .values(
                nivel=nivel,
                conclusionDescriptiva=conclusion,
                estado=estado,
                confirmadoPorId=confirmado_por_id,
                confirmadoEn=confirmado_en,
                version=NivelTrimestre.version + 1,
            )
        )
        self._sesion.flush()
        if int(res.rowcount or 0) == 0:
            return None
        actualizado = self._sesion.get(NivelTrimestre, nivel_id)
        if actualizado is not None:
            self._sesion.refresh(actualizado)
        return actualizado

    def obtener_situacion_final(
        self, estudiante_id: uuid.UUID, anio_lectivo_id: uuid.UUID
    ) -> SituacionFinal | None:
        return self._sesion.scalar(
            select(SituacionFinal).where(
                SituacionFinal.estudianteId == estudiante_id,
                SituacionFinal.anioLectivoId == anio_lectivo_id,
            )
        )

    def guardar_situacion_final(
        self,
        *,
        estudiante_id: uuid.UUID,
        anio_lectivo_id: uuid.UUID,
        codigo: str,
        observacion: str | None,
        es_manual: bool,
        decidida_por_id: uuid.UUID | None,
        calculada_en: datetime,
    ) -> SituacionFinal:
        existente = self.obtener_situacion_final(estudiante_id, anio_lectivo_id)
        if existente is None:
            sf = SituacionFinal(
                estudianteId=estudiante_id,
                anioLectivoId=anio_lectivo_id,
                codigo=codigo,
                observacion=observacion,
                esManual=es_manual,
                decididaPorId=decidida_por_id,
                calculadaEn=calculada_en,
            )
            self._sesion.add(sf)
            self._sesion.flush()
            return sf
        existente.codigo = codigo
        existente.observacion = observacion
        existente.esManual = es_manual
        existente.decididaPorId = decidida_por_id
        existente.calculadaEn = calculada_en
        self._sesion.flush()
        return existente

    # --- Observaciones y mensajería con lecturas y respuestas -----------------------------------

    def listar_observaciones_seccion(
        self, seccion_id: uuid.UUID, trimestre_id: uuid.UUID
    ) -> list[Observacion]:
        return list(
            self._sesion.scalars(
                select(Observacion)
                .where(Observacion.seccionId == seccion_id, Observacion.trimestreId == trimestre_id)
                .order_by(Observacion.creadoEn.desc())
            )
        )

    def crear_observacion(self, **datos: Any) -> Observacion:
        obs = Observacion(**datos)
        self._sesion.add(obs)
        self._sesion.flush()
        return obs

    def listar_mensajes_estudiante(
        self, seccion_id: uuid.UUID | None, estudiante_id: uuid.UUID
    ) -> list[Mensaje]:
        condiciones = [Mensaje.estudianteId == estudiante_id]
        if seccion_id is not None:
            condiciones.append((Mensaje.seccionId == seccion_id) & Mensaje.estudianteId.is_(None))
        consulta = (
            select(Mensaje)
            .where(Mensaje.estado == "publicada", or_(*condiciones))
            .order_by(Mensaje.creadoEn.desc())
        )
        return list(self._sesion.scalars(consulta))

    def listar_mensajes_autor(self, autor_id: uuid.UUID) -> list[Mensaje]:
        return list(
            self._sesion.scalars(
                select(Mensaje).where(Mensaje.autorId == autor_id).order_by(Mensaje.creadoEn.desc())
            )
        )

    def obtener_mensaje(self, mensaje_id: uuid.UUID) -> Mensaje | None:
        return self._sesion.get(Mensaje, mensaje_id)

    def crear_mensaje(self, **datos: Any) -> Mensaje:
        mensaje = Mensaje(**datos)
        self._sesion.add(mensaje)
        self._sesion.flush()
        return mensaje

    def confirmar_lectura(self, mensaje_id: uuid.UUID, usuario_id: uuid.UUID, ahora: datetime) -> bool:
        existente = self._sesion.scalar(
            select(LecturaMensaje).where(
                LecturaMensaje.mensajeId == mensaje_id, LecturaMensaje.usuarioId == usuario_id
            )
        )
        if existente is None:
            self._sesion.add(LecturaMensaje(mensajeId=mensaje_id, usuarioId=usuario_id, leidoEn=ahora))
            self._sesion.flush()
        return True

    def listar_lecturas_usuario(self, usuario_id: uuid.UUID, mensaje_ids: list[uuid.UUID]) -> set[uuid.UUID]:
        if not mensaje_ids:
            return set()
        return set(
            self._sesion.scalars(
                select(LecturaMensaje.mensajeId).where(
                    LecturaMensaje.usuarioId == usuario_id,
                    LecturaMensaje.mensajeId.in_(mensaje_ids),
                )
            )
        )

    def listar_respuestas_mensajes(self, mensaje_ids: list[uuid.UUID]) -> list[RespuestaMensaje]:
        if not mensaje_ids:
            return []
        return list(
            self._sesion.scalars(
                select(RespuestaMensaje)
                .where(RespuestaMensaje.mensajeId.in_(mensaje_ids))
                .order_by(RespuestaMensaje.creadoEn.asc())
            )
        )

    def crear_respuesta_mensaje(
        self, *, mensaje_id: uuid.UUID, autor_id: uuid.UUID, cuerpo: str, creado_en: datetime
    ) -> RespuestaMensaje:
        resp = RespuestaMensaje(mensajeId=mensaje_id, autorId=autor_id, cuerpo=cuerpo, creadoEn=creado_en)
        self._sesion.add(resp)
        self._sesion.flush()
        return resp
