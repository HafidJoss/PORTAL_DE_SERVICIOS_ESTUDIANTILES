"""Carga idempotente del catálogo oficial CNEB 2016: áreas, competencias y capacidades (RF03, ADR-001).

Los datos viven en `migrations/datos/cneb_2016.py`. La carga empareja lo que ya existe para no duplicarlo
ni cambiar sus `id`:
- áreas por (`nombre`, `nivel`);
- competencias por nombre normalizado dentro del área (o entre las transversales) y, si no, por código;
- capacidades por nombre normalizado dentro de la competencia.

Así adopta el subconjunto que crea la semilla de desarrollo y actualiza sus códigos al número oficial.

Revisión: 0004
Anterior: 0003
Creada: 2026-12-16
"""

import unicodedata
import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from migrations.datos.cneb_2016 import AREAS_CNEB, COMPETENCIAS_TRANSVERSALES, CompetenciaCneb

revision: str = "0004"
down_revision: str | Sequence[str] | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _normalizar(texto: str) -> str:
    """Compara nombres sin tildes, mayúsculas, espacios repetidos ni punto final."""
    sin_tildes = "".join(
        caracter for caracter in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(caracter)
    )
    return " ".join(sin_tildes.lower().split()).rstrip(".")


def _asegurar_asignatura(conexion: sa.Connection, nombre: str, nivel: str) -> uuid.UUID:
    existente = conexion.execute(
        sa.text("SELECT id FROM asignatura WHERE nombre = :nombre AND nivel = :nivel"),
        {"nombre": nombre, "nivel": nivel},
    ).scalar_one_or_none()
    if existente is not None:
        return existente
    return conexion.execute(
        sa.text("INSERT INTO asignatura (nombre, nivel) VALUES (:nombre, :nivel) RETURNING id"),
        {"nombre": nombre, "nivel": nivel},
    ).scalar_one()


def _asegurar_capacidades(conexion: sa.Connection, competencia_id: uuid.UUID, capacidades: Sequence[str]) -> None:
    existentes = {
        _normalizar(nombre): capacidad_id
        for capacidad_id, nombre in conexion.execute(
            sa.text('SELECT id, nombre FROM capacidad WHERE "competenciaId" = :competencia'),
            {"competencia": competencia_id},
        )
    }
    for orden, nombre in enumerate(capacidades, start=1):
        capacidad_id = existentes.get(_normalizar(nombre))
        if capacidad_id is None:
            conexion.execute(
                sa.text(
                    'INSERT INTO capacidad ("competenciaId", nombre, orden) VALUES (:competencia, :nombre, :orden)'
                ),
                {"competencia": competencia_id, "nombre": nombre, "orden": orden},
            )
        else:
            conexion.execute(
                sa.text("UPDATE capacidad SET nombre = :nombre, orden = :orden WHERE id = :id"),
                {"id": capacidad_id, "nombre": nombre, "orden": orden},
            )


def _asegurar_competencias(
    conexion: sa.Connection, asignatura_id: uuid.UUID | None, competencias: Sequence[CompetenciaCneb]
) -> None:
    es_transversal = asignatura_id is None
    filas = conexion.execute(
        sa.text(
            'SELECT id, codigo, nombre FROM competencia WHERE "asignaturaId" = :asignatura'
            if not es_transversal
            else 'SELECT id, codigo, nombre FROM competencia WHERE "esTransversal"'
        ),
        {"asignatura": asignatura_id},
    ).all()
    por_nombre = {_normalizar(nombre): competencia_id for competencia_id, _, nombre in filas}
    por_codigo = {codigo: competencia_id for competencia_id, codigo, _ in filas}

    for orden, competencia in enumerate(competencias, start=1):
        competencia_id = por_nombre.get(_normalizar(competencia.nombre)) or por_codigo.get(competencia.codigo)
        parametros = {
            "asignatura": asignatura_id,
            "codigo": competencia.codigo,
            "nombre": competencia.nombre,
            "transversal": es_transversal,
            "orden": orden,
        }
        if competencia_id is None:
            competencia_id = conexion.execute(
                sa.text(
                    'INSERT INTO competencia ("asignaturaId", codigo, nombre, "esTransversal", orden) '
                    "VALUES (:asignatura, :codigo, :nombre, :transversal, :orden) RETURNING id"
                ),
                parametros,
            ).scalar_one()
        else:
            conexion.execute(
                sa.text("UPDATE competencia SET codigo = :codigo, nombre = :nombre, orden = :orden WHERE id = :id"),
                {**parametros, "id": competencia_id},
            )
        _asegurar_capacidades(conexion, competencia_id, competencia.capacidades)


def upgrade() -> None:
    conexion = op.get_bind()
    for area in AREAS_CNEB:
        asignatura_id = _asegurar_asignatura(conexion, area.nombre, area.nivel)
        _asegurar_competencias(conexion, asignatura_id, area.competencias)
    _asegurar_competencias(conexion, None, COMPETENCIAS_TRANSVERSALES)


def _ids_competencias_oficiales(conexion: sa.Connection) -> list[uuid.UUID]:
    ids: list[uuid.UUID] = []
    for area in AREAS_CNEB:
        ids.extend(
            conexion.execute(
                sa.text(
                    'SELECT c.id FROM competencia c JOIN asignatura a ON a.id = c."asignaturaId" '
                    "WHERE a.nombre = :nombre AND a.nivel = :nivel AND c.codigo = ANY(:codigos)"
                ),
                {"nombre": area.nombre, "nivel": area.nivel, "codigos": [c.codigo for c in area.competencias]},
            ).scalars()
        )
    ids.extend(
        conexion.execute(
            sa.text('SELECT id FROM competencia WHERE "esTransversal" AND codigo = ANY(:codigos)'),
            {"codigos": [c.codigo for c in COMPETENCIAS_TRANSVERSALES]},
        ).scalars()
    )
    return ids


def downgrade() -> None:
    """Retira el catálogo oficial salvo lo que ya está referenciado por actividades, niveles o asignaciones."""
    conexion = op.get_bind()
    competencias = _ids_competencias_oficiales(conexion)
    capacidades_oficiales = sorted(
        {nombre for area in AREAS_CNEB for c in area.competencias for nombre in c.capacidades}
        | {nombre for c in COMPETENCIAS_TRANSVERSALES for nombre in c.capacidades}
    )
    conexion.execute(
        sa.text(
            'DELETE FROM capacidad k WHERE k."competenciaId" = ANY(:competencias) AND k.nombre = ANY(:nombres) '
            'AND NOT EXISTS (SELECT 1 FROM "criterioSesion" cs WHERE cs."capacidadId" = k.id)'
        ),
        {"competencias": competencias, "nombres": capacidades_oficiales},
    )
    conexion.execute(
        sa.text(
            "DELETE FROM competencia c WHERE c.id = ANY(:competencias) "
            'AND NOT EXISTS (SELECT 1 FROM capacidad k WHERE k."competenciaId" = c.id) '
            'AND NOT EXISTS (SELECT 1 FROM actividad a WHERE a."competenciaId" = c.id) '
            'AND NOT EXISTS (SELECT 1 FROM "nivelTrimestre" n WHERE n."competenciaId" = c.id)'
        ),
        {"competencias": competencias},
    )
    for area in AREAS_CNEB:
        conexion.execute(
            sa.text(
                "DELETE FROM asignatura s WHERE s.nombre = :nombre AND s.nivel = :nivel "
                'AND NOT EXISTS (SELECT 1 FROM competencia c WHERE c."asignaturaId" = s.id) '
                'AND NOT EXISTS (SELECT 1 FROM "asignacionDocente" d WHERE d."asignaturaId" = s.id) '
                'AND NOT EXISTS (SELECT 1 FROM actividad a WHERE a."asignaturaId" = s.id)'
            ),
            {"nombre": area.nombre, "nivel": area.nivel},
        )
