# Spec: base-de-datos · Requirement: Estandarización de nomenclatura física en camelCase (DA04, ADR-008, ADR-010)
"""Pruebas unitarias del validador de nomenclatura física, sin base de datos."""

import sqlalchemy as sa

from app.core.database import CONVENCION_NOMBRES
from app.core.nomenclatura_bd import Incumplimiento, es_camel_case, validar_metadata


def _metadata() -> sa.MetaData:
    return sa.MetaData(naming_convention=CONVENCION_NOMBRES)


def _tabla_valida(metadata: sa.MetaData, nombre: str = "anioLectivo") -> sa.Table:
    return sa.Table(
        nombre,
        metadata,
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("fechaInicio", sa.Date, nullable=False),
    )


def _nombres(incumplimientos: list[Incumplimiento]) -> set[str]:
    return {incumplimiento.nombre for incumplimiento in incumplimientos}


def test_es_camel_case_acepta_y_rechaza_formatos():
    assert es_camel_case("nivelTrimestre")
    assert es_camel_case("id")
    assert not es_camel_case("nivel_trimestre")
    assert not es_camel_case("NivelTrimestre")
    assert not es_camel_case("año")
    assert not es_camel_case("")


def test_metadata_valida_no_reporta_incumplimientos():
    metadata = _metadata()
    padre = _tabla_valida(metadata)
    sa.Table(
        "trimestre",
        metadata,
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("anioLectivoId", sa.Uuid, sa.ForeignKey(padre.c.id), nullable=False, index=True),
        sa.Column("numero", sa.SmallInteger, nullable=False),
        sa.Column("estado", sa.Enum("aperturado", "enEvaluacion", name="enumEstadoTrimestre")),
        sa.UniqueConstraint("anioLectivoId", "numero"),
        sa.CheckConstraint('"numero" BETWEEN 1 AND 3', name="NumeroRango"),
    )

    assert validar_metadata(metadata) == []


def test_convencion_genera_nombres_camel_case_con_prefijo():
    metadata = _metadata()
    padre = _tabla_valida(metadata)
    hija = sa.Table(
        "matricula",
        metadata,
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("seccionId", sa.Uuid, sa.ForeignKey(padre.c.id), index=True),
        sa.UniqueConstraint("id", "seccionId"),
        sa.CheckConstraint("true", name="Prueba"),
    )
    nombres = {restriccion.name for restriccion in hija.constraints} | {indice.name for indice in hija.indexes}

    assert {
        "pkMatricula",
        "fkMatriculaSeccionId",
        "uqMatriculaIdSeccionId",
        "ckMatriculaPrueba",
        "ixMatriculaSeccionId",
    } <= nombres


def test_rechaza_tabla_en_plural():
    metadata = _metadata()
    _tabla_valida(metadata, "usuarios")

    incumplimientos = validar_metadata(metadata)

    assert any(i.objeto == "tabla" and i.nombre == "usuarios" and "singular" in i.regla for i in incumplimientos)


def test_rechaza_tabla_y_columna_en_snake_case():
    metadata = _metadata()
    sa.Table(
        "orden_item",
        metadata,
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("nombre_completo", sa.String(80)),
    )

    nombres = _nombres(validar_metadata(metadata))

    assert "orden_item" in nombres
    assert "orden_item.nombre_completo" in nombres


def test_rechaza_caracteres_no_ascii():
    metadata = _metadata()
    _tabla_valida(metadata, "año")

    assert "año" in _nombres(validar_metadata(metadata))


def test_rechaza_clave_primaria_entera_autoincremental():
    metadata = _metadata()
    sa.Table("seccion", metadata, sa.Column("id", sa.Integer, primary_key=True, autoincrement=True))

    incumplimientos = validar_metadata(metadata)

    assert any(i.objeto == "clave primaria" and i.nombre == "seccion.id" and "UUID" in i.regla for i in incumplimientos)


def test_rechaza_clave_primaria_con_nombre_distinto_de_id():
    metadata = _metadata()
    sa.Table("seccion", metadata, sa.Column("seccionId", sa.Uuid, primary_key=True))

    assert any(i.objeto == "clave primaria" and i.nombre == "seccion.seccionId" for i in validar_metadata(metadata))


def test_rechaza_clave_foranea_sin_sufijo_id():
    metadata = _metadata()
    padre = _tabla_valida(metadata)
    sa.Table(
        "trimestre",
        metadata,
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("anioLectivo", sa.Uuid, sa.ForeignKey(padre.c.id)),
    )

    assert any(i.objeto == "clave foránea" and i.nombre == "trimestre.anioLectivo" for i in validar_metadata(metadata))


def test_rechaza_nombre_de_indice_mayor_a_63_caracteres():
    metadata = _metadata()
    tabla = _tabla_valida(metadata)
    nombre_largo = "ix" + "Muy" * 25
    sa.Index(nombre_largo, tabla.c.fechaInicio)

    assert any(
        i.objeto == "índice" and i.nombre == nombre_largo and "63" in i.regla for i in validar_metadata(metadata)
    )


def test_rechaza_indice_sin_prefijo_ix():
    metadata = _metadata()
    tabla = _tabla_valida(metadata)
    sa.Index(sa.sql.elements.conv("idx_fecha"), tabla.c.fechaInicio)

    assert "idx_fecha" in _nombres(validar_metadata(metadata))


def test_rechaza_enum_con_nombre_o_valores_fuera_del_estandar():
    metadata = _metadata()
    sa.Table(
        "trimestre",
        metadata,
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("estado", sa.Enum("En Evaluación", "cerrado", name="estado_trimestre")),
    )

    nombres = _nombres(validar_metadata(metadata))

    assert "estado_trimestre" in nombres
    assert "estado_trimestre.En Evaluación" in nombres


def test_excluye_tabla_tecnica_de_alembic():
    metadata = _metadata()
    sa.Table("alembic_version", metadata, sa.Column("version_num", sa.String(32), primary_key=True))

    assert validar_metadata(metadata) == []
