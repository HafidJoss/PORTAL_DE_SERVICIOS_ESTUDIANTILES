"""Validación automatizada del estándar físico camelCase (ADR-010, docs/06-estandares/base-de-datos.md).

Funciones puras sobre una `MetaData` de SQLAlchemy: no necesitan base de datos.
"""

import re
from dataclasses import dataclass

import sqlalchemy as sa

LONGITUD_MAXIMA = 63
TABLAS_EXCLUIDAS = frozenset({"alembic_version"})
_CAMEL_CASE = re.compile(r"^[a-z][a-z0-9]*(?:[A-Z][a-z0-9]*)*$")
_PREFIJOS = {
    sa.PrimaryKeyConstraint: "pk",
    sa.ForeignKeyConstraint: "fk",
    sa.UniqueConstraint: "uq",
    sa.CheckConstraint: "ck",
}


@dataclass(frozen=True)
class Incumplimiento:
    objeto: str
    nombre: str
    regla: str


def es_camel_case(nombre: str) -> bool:
    return bool(_CAMEL_CASE.fullmatch(nombre))


def _ultima_palabra(nombre: str) -> str:
    return re.split(r"(?=[A-Z])", nombre)[-1]


def _validar_identificador(objeto: str, nombre: str, prefijo: str | None = None) -> list[Incumplimiento]:
    errores = []
    if not es_camel_case(nombre):
        errores.append(Incumplimiento(objeto, nombre, "debe estar en camelCase ASCII sin guiones bajos"))
    if prefijo and not (nombre.startswith(prefijo) and nombre[len(prefijo) : len(prefijo) + 1].isupper()):
        errores.append(Incumplimiento(objeto, nombre, f"debe empezar con el prefijo '{prefijo}'"))
    if len(nombre) > LONGITUD_MAXIMA:
        errores.append(Incumplimiento(objeto, nombre, f"supera {LONGITUD_MAXIMA} caracteres"))
    return errores


def _validar_tabla(tabla: sa.Table) -> list[Incumplimiento]:
    errores = _validar_identificador("tabla", tabla.name)
    if _ultima_palabra(tabla.name).endswith("s"):
        errores.append(Incumplimiento("tabla", tabla.name, "debe estar en singular"))

    columnas_pk = list(tabla.primary_key.columns)
    if [columna.name for columna in columnas_pk] != ["id"] or not isinstance(columnas_pk[0].type, sa.Uuid):
        for columna in columnas_pk or [None]:
            nombre = f"{tabla.name}.{columna.name}" if columna is not None else tabla.name
            errores.append(Incumplimiento("clave primaria", nombre, "debe ser una única columna 'id' de tipo UUID"))

    for columna in tabla.columns:
        nombre = f"{tabla.name}.{columna.name}"
        if not es_camel_case(columna.name):
            errores.append(Incumplimiento("columna", nombre, "debe estar en camelCase ASCII sin guiones bajos"))
        if columna.foreign_keys and not columna.primary_key and not columna.name.endswith("Id"):
            errores.append(Incumplimiento("clave foránea", nombre, "debe terminar en 'Id'"))
        if isinstance(columna.type, sa.Enum):
            errores.extend(_validar_enum(columna.type))

    for restriccion in tabla.constraints:
        prefijo = _PREFIJOS.get(type(restriccion))
        if restriccion.name is None or prefijo is None:
            continue
        errores.extend(_validar_identificador("restricción", str(restriccion.name), prefijo))

    for indice in tabla.indexes:
        errores.extend(_validar_identificador("índice", str(indice.name), "ix"))
    return errores


def _validar_enum(tipo: sa.Enum) -> list[Incumplimiento]:
    nombre = tipo.name or "<sin nombre>"
    errores = _validar_identificador("tipo enumerado", nombre, "enum")
    for valor in tipo.enums:
        if not es_camel_case(valor):
            errores.append(Incumplimiento("valor de enum", f"{nombre}.{valor}", "debe estar en camelCase ASCII"))
    return errores


def validar_metadata(metadata: sa.MetaData, excluir: frozenset[str] = TABLAS_EXCLUIDAS) -> list[Incumplimiento]:
    """Devuelve cada tabla, columna, restricción, índice o enum que incumple el estándar."""
    errores: list[Incumplimiento] = []
    for tabla in metadata.sorted_tables:
        if tabla.name not in excluir:
            errores.extend(_validar_tabla(tabla))
    # Un enum compartido entre tablas se reporta una sola vez.
    return list(dict.fromkeys(errores))
