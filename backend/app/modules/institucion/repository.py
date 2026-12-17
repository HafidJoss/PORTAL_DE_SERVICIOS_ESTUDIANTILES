"""Repositorio PostgreSQL del módulo de institución (RF03–RF05, RF31). Sin commit (Unit of Work)."""

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import delete, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .exceptions import SeccionConHistorialError
from .models import (
    AnioLectivo,
    AsignacionDocente,
    Asignatura,
    Capacidad,
    Competencia,
    Seccion,
    SolicitudOperativa,
    Trimestre,
)


class RepositorioInstitucionBD:
    """Acceso a datos relacional del módulo de institución sobre PostgreSQL."""

    def __init__(self, sesion: Session) -> None:
        self._sesion = sesion

    # --- Año lectivo y trimestres ---------------------------------------------------------------

    def obtener_anio_vigente(self) -> AnioLectivo | None:
        """Devuelve el año lectivo marcado como vigente."""
        return self._sesion.scalar(
            select(AnioLectivo).where(AnioLectivo.vigente.is_(True)).limit(1)
        )

    def listar_anios_lectivos(self) -> list[int]:
        """Devuelve los años lectivos registrados en orden ascendente."""
        return list(self._sesion.scalars(select(AnioLectivo.anio).order_by(AnioLectivo.anio.asc())))

    def desmarcar_anio_vigente(self) -> None:
        """Quita la marca de vigente al año lectivo actual, si existe."""
        self._sesion.execute(update(AnioLectivo).where(AnioLectivo.vigente.is_(True)).values(vigente=False))

    def crear_anio_lectivo(self, *, anio: int, fecha_inicio: date, fecha_fin: date) -> AnioLectivo | None:
        """Crea el año vigente; devuelve None si otra apertura concurrente ya lo creó (claves únicas)."""
        nuevo = AnioLectivo(anio=anio, fechaInicio=fecha_inicio, fechaFin=fecha_fin, vigente=True)
        try:
            with self._sesion.begin_nested():
                self._sesion.add(nuevo)
        except IntegrityError:
            return None
        return nuevo

    def crear_trimestres(self, anio_lectivo_id: uuid.UUID, trimestres: list[dict[str, Any]]) -> list[Trimestre]:
        """Crea los trimestres del año en estado `aperturado` (valor por defecto de la columna)."""
        creados = [Trimestre(anioLectivoId=anio_lectivo_id, **datos) for datos in trimestres]
        self._sesion.add_all(creados)
        self._sesion.flush()
        return creados

    def actualizar_fechas_anio(self, anio_lectivo_id: uuid.UUID, **campos: Any) -> None:
        """Actualiza `fechaInicio` o `fechaFin` del año lectivo."""
        self._sesion.execute(update(AnioLectivo).where(AnioLectivo.id == anio_lectivo_id).values(**campos))

    def listar_trimestres(self, anio_lectivo_id: uuid.UUID) -> list[Trimestre]:
        """Lista los trimestres del año lectivo ordenados por número (1..3)."""
        return list(
            self._sesion.scalars(
                select(Trimestre)
                .where(Trimestre.anioLectivoId == anio_lectivo_id)
                .order_by(Trimestre.numero.asc())
            )
        )

    def obtener_trimestre_por_numero(self, anio_lectivo_id: uuid.UUID, numero: int) -> Trimestre | None:
        """Obtiene un trimestre por su año lectivo y número (1..3)."""
        return self._sesion.scalar(
            select(Trimestre).where(
                Trimestre.anioLectivoId == anio_lectivo_id,
                Trimestre.numero == numero,
            )
        )

    def actualizar_trimestre_optimista(
        self,
        trimestre_id: uuid.UUID,
        version_esperada: int,
        **campos: Any,
    ) -> Trimestre | None:
        """Actualiza un trimestre solo si `version == version_esperada`, incrementando `version` atómicamente."""
        resultado = self._sesion.execute(
            update(Trimestre)
            .where(Trimestre.id == trimestre_id, Trimestre.version == version_esperada)
            .values(**campos, version=Trimestre.version + 1)
        )
        if resultado.rowcount != 1:
            return None
        return self._sesion.get(Trimestre, trimestre_id, populate_existing=True)

    # --- Solicitudes operativas -----------------------------------------------------------------

    def listar_solicitudes(self) -> list[SolicitudOperativa]:
        """Lista solicitudes ordenadas con pendientes primero y más recientes arriba."""
        return list(
            self._sesion.scalars(
                select(SolicitudOperativa).order_by(
                    SolicitudOperativa.atendida.asc(),
                    SolicitudOperativa.creadoEn.desc(),
                    SolicitudOperativa.id.asc(),
                )
            )
        )

    def obtener_solicitud(self, solicitud_id: uuid.UUID) -> SolicitudOperativa | None:
        """Obtiene una solicitud operativa por UUID."""
        return self._sesion.get(SolicitudOperativa, solicitud_id)

    def marcar_solicitud_atendida(
        self,
        solicitud_id: uuid.UUID,
        *,
        atendida_por_id: uuid.UUID | None,
        atendida_en: datetime,
    ) -> SolicitudOperativa | None:
        """Marca una solicitud operativa como atendida y sincroniza en la sesión."""
        solicitud = self._sesion.get(SolicitudOperativa, solicitud_id)
        if solicitud is None:
            return None
        solicitud.atendida = True
        solicitud.leida = False
        solicitud.atendidaEn = atendida_en
        solicitud.atendidaPorId = atendida_por_id
        self._sesion.flush()
        return solicitud

    # --- Secciones ------------------------------------------------------------------------------

    def listar_secciones(
        self,
        anio_lectivo_id: uuid.UUID,
        *,
        nivel: str | None = None,
        grado: int | None = None,
    ) -> list[Seccion]:
        """Lista secciones de un año lectivo filtrables por nivel y grado."""
        consulta = select(Seccion).where(Seccion.anioLectivoId == anio_lectivo_id)
        if nivel is not None:
            consulta = consulta.where(Seccion.nivel == nivel)
        if grado is not None:
            consulta = consulta.where(Seccion.grado == grado)
        consulta = consulta.order_by(Seccion.nivel.asc(), Seccion.grado.asc(), Seccion.letra.asc())
        return list(self._sesion.scalars(consulta))

    def obtener_seccion(self, seccion_id: uuid.UUID) -> Seccion | None:
        """Obtiene una sección por UUID."""
        return self._sesion.get(Seccion, seccion_id)

    def obtener_secciones_por_ids(self, seccion_ids: list[uuid.UUID]) -> list[Seccion]:
        """Obtiene múltiples secciones por sus UUIDs en una sola consulta."""
        if not seccion_ids:
            return []
        return list(self._sesion.scalars(select(Seccion).where(Seccion.id.in_(seccion_ids))))

    def crear_seccion(
        self,
        *,
        anio_lectivo_id: uuid.UUID,
        nivel: str,
        grado: int,
        letra: str,
        tutor_id: uuid.UUID | None,
        auxiliar_id: uuid.UUID | None,
    ) -> Seccion:
        """Crea y sincroniza una nueva sección escolar."""
        seccion = Seccion(
            anioLectivoId=anio_lectivo_id,
            nivel=nivel,
            grado=grado,
            letra=letra,
            tutorId=tutor_id,
            auxiliarId=auxiliar_id,
        )
        self._sesion.add(seccion)
        self._sesion.flush()
        return seccion

    def actualizar_seccion(self, seccion_id: uuid.UUID, **campos: Any) -> Seccion | None:
        """Actualiza campos permitidos de una sección y sincroniza en la sesión."""
        seccion = self._sesion.get(Seccion, seccion_id)
        if seccion is None:
            return None
        for campo, valor in campos.items():
            setattr(seccion, campo, valor)
        self._sesion.flush()
        return seccion

    def eliminar_asignaciones_de_seccion(self, seccion_id: uuid.UUID) -> int:
        """Elimina las asignaciones docentes asociadas a una sección."""
        resultado = self._sesion.execute(
            delete(AsignacionDocente).where(AsignacionDocente.seccionId == seccion_id)
        )
        self._sesion.flush()
        return int(resultado.rowcount or 0)

    def eliminar_seccion(self, seccion_id: uuid.UUID) -> bool:
        """Elimina una sección y su plana docente en un savepoint; traduce FK 23503 a 409."""
        seccion = self._sesion.get(Seccion, seccion_id)
        if seccion is None:
            return False
        try:
            with self._sesion.begin_nested():
                self._sesion.execute(
                    delete(AsignacionDocente).where(AsignacionDocente.seccionId == seccion_id)
                )
                self._sesion.delete(seccion)
                self._sesion.flush()
        except IntegrityError as error:
            codigo_sql = getattr(error.orig, "sqlstate", None) or getattr(error.orig, "pgcode", None)
            if codigo_sql == "23503":
                raise SeccionConHistorialError(
                    "La sección tiene historial registrado (asistencia, actividades, niveles o reportes) "
                    "y no puede eliminarse."
                ) from error
            raise
        return True

    # --- Catálogo CNEB y asignaciones docentes --------------------------------------------------

    def listar_asignaturas(self, *, nivel: str | None = None, solo_activas: bool = False) -> list[Asignatura]:
        """Lista asignaturas curriculares filtrables por nivel y, opcionalmente, solo las activas."""
        consulta = select(Asignatura)
        if nivel is not None:
            consulta = consulta.where(Asignatura.nivel == nivel)
        if solo_activas:
            consulta = consulta.where(Asignatura.activa.is_(True))
        return list(self._sesion.scalars(consulta.order_by(Asignatura.nombre.asc())))

    def actualizar_asignatura(self, asignatura_id: uuid.UUID, **campos: Any) -> Asignatura | None:
        """Actualiza campos de un área curricular (por ejemplo `activa`)."""
        asignatura = self._sesion.get(Asignatura, asignatura_id)
        if asignatura is None:
            return None
        for clave, valor in campos.items():
            setattr(asignatura, clave, valor)
        self._sesion.flush()
        return asignatura

    def listar_secciones_con_asignacion(self, anio_lectivo_id: uuid.UUID, asignatura_id: uuid.UUID) -> list[Seccion]:
        """Secciones del año con titular o suplente asignado en el área indicada."""
        return list(
            self._sesion.scalars(
                select(Seccion)
                .join(AsignacionDocente, AsignacionDocente.seccionId == Seccion.id)
                .where(
                    Seccion.anioLectivoId == anio_lectivo_id,
                    AsignacionDocente.asignaturaId == asignatura_id,
                    or_(AsignacionDocente.titularId.is_not(None), AsignacionDocente.suplenteId.is_not(None)),
                )
                .order_by(Seccion.grado.asc(), Seccion.letra.asc())
            )
        )

    def obtener_asignatura_por_id(self, asignatura_id: uuid.UUID) -> Asignatura | None:
        """Obtiene una asignatura por UUID."""
        return self._sesion.get(Asignatura, asignatura_id)

    def obtener_asignatura_por_nombre_y_nivel(self, nombre: str, nivel: str) -> Asignatura | None:
        """Busca una asignatura por nombre exacto y nivel educativo."""
        return self._sesion.scalar(
            select(Asignatura).where(Asignatura.nombre == nombre, Asignatura.nivel == nivel)
        )

    def listar_competencias(
        self,
        *,
        asignatura_ids: list[uuid.UUID] | None = None,
        solo_transversales: bool = False,
    ) -> list[Competencia]:
        """Lista competencias CNEB por asignaturas o transversales ordenadas por `orden`."""
        consulta = select(Competencia)
        if solo_transversales:
            consulta = consulta.where(Competencia.esTransversal.is_(True), Competencia.asignaturaId.is_(None))
        elif asignatura_ids is not None:
            if not asignatura_ids:
                return []
            consulta = consulta.where(Competencia.asignaturaId.in_(asignatura_ids))
        return list(
            self._sesion.scalars(consulta.order_by(Competencia.orden.asc(), Competencia.codigo.asc()))
        )

    def listar_capacidades(self, competencia_ids: list[uuid.UUID]) -> list[Capacidad]:
        """Lista las capacidades CNEB pertenecientes a un conjunto de competencias."""
        if not competencia_ids:
            return []
        return list(
            self._sesion.scalars(
                select(Capacidad)
                .where(Capacidad.competenciaId.in_(competencia_ids))
                .order_by(Capacidad.orden.asc())
            )
        )

    def listar_asignaciones_seccion(self, seccion_id: uuid.UUID) -> list[AsignacionDocente]:
        """Lista las asignaciones docentes registradas para una sección."""
        return list(
            self._sesion.scalars(
                select(AsignacionDocente).where(AsignacionDocente.seccionId == seccion_id)
            )
        )

    def obtener_asignacion(self, seccion_id: uuid.UUID, asignatura_id: uuid.UUID) -> AsignacionDocente | None:
        """Obtiene la asignación docente de una asignatura en una sección."""
        return self._sesion.scalar(
            select(AsignacionDocente).where(
                AsignacionDocente.seccionId == seccion_id,
                AsignacionDocente.asignaturaId == asignatura_id,
            )
        )

    def guardar_asignacion(
        self,
        *,
        seccion_id: uuid.UUID,
        asignatura_id: uuid.UUID,
        titular_id: uuid.UUID | None,
        suplente_id: uuid.UUID | None,
    ) -> AsignacionDocente:
        """Crea o actualiza una asignación docente para `(seccion_id, asignatura_id)`."""
        asignacion = self.obtener_asignacion(seccion_id, asignatura_id)
        if asignacion is None:
            asignacion = AsignacionDocente(
                seccionId=seccion_id,
                asignaturaId=asignatura_id,
                titularId=titular_id,
                suplenteId=suplente_id,
            )
            self._sesion.add(asignacion)
        else:
            asignacion.titularId = titular_id
            asignacion.suplenteId = suplente_id
        self._sesion.flush()
        return asignacion

    def secciones_de_personal(self, anio_lectivo_id: uuid.UUID, personal_id: uuid.UUID) -> list[Seccion]:
        """Devuelve las secciones donde el miembro de personal es tutor, titular o suplente."""
        sub_asignaciones = select(AsignacionDocente.seccionId).where(
            or_(
                AsignacionDocente.titularId == personal_id,
                AsignacionDocente.suplenteId == personal_id,
            )
        )
        return list(
            self._sesion.scalars(
                select(Seccion)
                .where(
                    Seccion.anioLectivoId == anio_lectivo_id,
                    or_(Seccion.tutorId == personal_id, Seccion.id.in_(sub_asignaciones)),
                )
                .order_by(Seccion.nivel.asc(), Seccion.grado.asc(), Seccion.letra.asc())
            )
        )
