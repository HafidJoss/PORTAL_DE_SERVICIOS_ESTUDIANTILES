"""Agrega `asignatura.activa` y las claves únicas del catálogo CNEB y del año vigente (RF03, RF05, ADR-010).

Revisión: 0003
Anterior: 0002
Creada: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Cada clave nueva con la consulta que detecta filas que la violarían antes de crearla.
_VERIFICACIONES_DUPLICADOS: tuple[tuple[str, str], ...] = (
    (
        "competencias con el mismo código en una misma área",
        "SELECT \"asignaturaId\"::text || ' / ' || codigo FROM competencia "
        'WHERE "asignaturaId" IS NOT NULL GROUP BY "asignaturaId", codigo HAVING count(*) > 1',
    ),
    (
        "competencias transversales con el mismo código",
        'SELECT codigo FROM competencia WHERE "esTransversal" GROUP BY codigo HAVING count(*) > 1',
    ),
    (
        "capacidades con el mismo nombre en una misma competencia",
        "SELECT \"competenciaId\"::text || ' / ' || nombre FROM capacidad "
        'GROUP BY "competenciaId", nombre HAVING count(*) > 1',
    ),
    (
        "más de un año lectivo vigente",
        "SELECT string_agg(anio::text, ', ') FROM \"anioLectivo\" WHERE vigente HAVING count(*) > 1",
    ),
)


def _verificar_sin_duplicados() -> None:
    conexion = op.get_bind()
    for descripcion, consulta in _VERIFICACIONES_DUPLICADOS:
        filas = [fila[0] for fila in conexion.execute(sa.text(consulta))]
        if filas:
            raise RuntimeError(
                f"No se puede aplicar la migración 0003: hay {descripcion} ({'; '.join(filas[:5])}). "
                "Corrige los datos duplicados y vuelve a migrar."
            )


def upgrade() -> None:
    _verificar_sin_duplicados()
    op.add_column(
        "asignatura",
        sa.Column("activa", sa.Boolean(), server_default=sa.text("true"), nullable=False),
    )
    op.create_unique_constraint(op.f("uqCompetenciaAsignaturaIdCodigo"), "competencia", ["asignaturaId", "codigo"])
    op.create_index(
        "ixCompetenciaTransversalCodigo",
        "competencia",
        ["codigo"],
        unique=True,
        postgresql_where=sa.text('"esTransversal"'),
    )
    op.create_unique_constraint(op.f("uqCapacidadCompetenciaIdNombre"), "capacidad", ["competenciaId", "nombre"])
    op.create_index(
        "ixAnioLectivoVigente",
        "anioLectivo",
        ["vigente"],
        unique=True,
        postgresql_where=sa.text('"vigente"'),
    )


def downgrade() -> None:
    op.drop_index("ixAnioLectivoVigente", table_name="anioLectivo", postgresql_where=sa.text('"vigente"'))
    op.drop_constraint(op.f("uqCapacidadCompetenciaIdNombre"), "capacidad", type_="unique")
    op.drop_index(
        "ixCompetenciaTransversalCodigo", table_name="competencia", postgresql_where=sa.text('"esTransversal"')
    )
    op.drop_constraint(op.f("uqCompetenciaAsignaturaIdCodigo"), "competencia", type_="unique")
    op.drop_column("asignatura", "activa")
