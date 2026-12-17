"""Repositorio PostgreSQL del módulo de matrículas sobre la tabla `matricula` (RF21, HU13)."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .exceptions import MatriculaDuplicadaError
from .models import Matricula


class RepositorioMatriculasBD:
    """Persistencia de matrículas, pool sin sección y conteos de ocupación en PostgreSQL."""

    def __init__(self, sesion: Session) -> None:
        self._sesion = sesion

    def listar_pool(self, anio_lectivo_id: uuid.UUID) -> list[Matricula]:
        """Devuelve las matrículas del año lectivo sin sección asignada (usa `ixMatriculaPool`)."""
        consulta = (
            select(Matricula)
            .where(Matricula.anioLectivoId == anio_lectivo_id, Matricula.seccionId.is_(None))
            .order_by(Matricula.nivel, Matricula.grado, Matricula.creadoEn)
        )
        return list(self._sesion.scalars(consulta).all())

    def listar_por_seccion(self, seccion_id: uuid.UUID) -> list[Matricula]:
        """Devuelve todas las matrículas asignadas a una sección (usa `ixMatriculaSeccionEstado`)."""
        consulta = (
            select(Matricula)
            .where(Matricula.seccionId == seccion_id)
            .order_by(Matricula.creadoEn)
        )
        return list(self._sesion.scalars(consulta).all())

    def obtener_por_estudiante_y_anio(
        self, estudiante_id: uuid.UUID, anio_lectivo_id: uuid.UUID
    ) -> Matricula | None:
        """Busca la matrícula única de un estudiante en un año lectivo."""
        consulta = select(Matricula).where(
            Matricula.estudianteId == estudiante_id,
            Matricula.anioLectivoId == anio_lectivo_id,
        )
        return self._sesion.scalar(consulta)

    def obtener_activas_por_estudiantes(
        self, estudiante_ids: list[uuid.UUID], anio_lectivo_id: uuid.UUID
    ) -> list[Matricula]:
        """Devuelve las matrículas activas de los estudiantes indicados en el año lectivo."""
        if not estudiante_ids:
            return []
        consulta = select(Matricula).where(
            Matricula.estudianteId.in_(estudiante_ids),
            Matricula.anioLectivoId == anio_lectivo_id,
            Matricula.estado == "activo",
        )
        return list(self._sesion.scalars(consulta).all())

    def obtener_por_estudiantes_y_anio(
        self, estudiante_ids: list[uuid.UUID], anio_lectivo_id: uuid.UUID
    ) -> list[Matricula]:
        """Devuelve todas las matrículas (activas, retiradas o trasladadas) en el año lectivo."""
        if not estudiante_ids:
            return []
        consulta = select(Matricula).where(
            Matricula.estudianteId.in_(estudiante_ids),
            Matricula.anioLectivoId == anio_lectivo_id,
        )
        return list(self._sesion.scalars(consulta).all())

    def contar_en_seccion(self, seccion_id: uuid.UUID) -> int:
        """Cuenta los estudiantes asignados a una sección (bloqueo de eliminación RF03)."""
        consulta = select(func.count()).select_from(Matricula).where(Matricula.seccionId == seccion_id)
        return int(self._sesion.scalar(consulta) or 0)

    def contar_por_secciones(self, seccion_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
        """Cuenta estudiantes agrupados por sección en una sola consulta sin N+1."""
        if not seccion_ids:
            return {}
        conteos = dict.fromkeys(seccion_ids, 0)
        consulta = (
            select(Matricula.seccionId, func.count())
            .where(Matricula.seccionId.in_(seccion_ids))
            .group_by(Matricula.seccionId)
        )
        for seccion_id, total in self._sesion.execute(consulta).all():
            if seccion_id is not None:
                conteos[seccion_id] = int(total)
        return conteos

    def guardar(self, matricula: Matricula) -> Matricula:
        """Registra o actualiza una matrícula dentro de la sesión actual sin confirmar."""
        self._sesion.add(matricula)
        self._sesion.flush()
        return matricula

    def crear_matricula(
        self,
        *,
        estudiante_id: uuid.UUID,
        anio_lectivo_id: uuid.UUID,
        nivel: str,
        grado: int,
        observacion: str | None = None,
    ) -> Matricula:
        """Crea una matrícula en el año vigente sin sección y en estado activo; traduce conflicto único a 409."""
        matricula = Matricula(
            estudianteId=estudiante_id,
            anioLectivoId=anio_lectivo_id,
            seccionId=None,
            nivel=nivel,
            grado=grado,
            estado="activo",
            observacion=observacion,
        )
        try:
            with self._sesion.begin_nested():
                self._sesion.add(matricula)
                self._sesion.flush()
        except IntegrityError as error:
            raise MatriculaDuplicadaError(
                "El estudiante ya cuenta con una matrícula registrada en el año lectivo vigente."
            ) from error
        return matricula

    def estudiantes_matriculados_en_anio(
        self, estudiante_ids: list[uuid.UUID], anio_lectivo_id: uuid.UUID
    ) -> set[uuid.UUID]:
        """Devuelve en una sola consulta qué `estudiante_id` tienen matrícula en el año lectivo indicado."""
        if not estudiante_ids:
            return set()
        consulta = select(Matricula.estudianteId).where(
            Matricula.estudianteId.in_(estudiante_ids),
            Matricula.anioLectivoId == anio_lectivo_id,
        )
        return set(self._sesion.scalars(consulta).all())
