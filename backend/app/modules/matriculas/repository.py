"""Repositorio PostgreSQL del módulo de matrículas sobre la tabla `matricula` (RF21, HU13)."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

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
