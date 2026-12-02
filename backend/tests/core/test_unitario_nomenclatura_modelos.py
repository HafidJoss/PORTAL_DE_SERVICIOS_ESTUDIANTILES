# Spec: base-de-datos · Requirement: Privacidad de identificadores y propiedad modular de entidades (DA02, ADR-008)
# Spec: base-de-datos · Requirement: Concurrencia optimista, índices de lectura sin caché e inmutabilidad de auditoría (AC01, ADR-005, ADR-006, RF18)  # noqa: E501
"""Pruebas unitarias del esquema declarado en los models.py de los 9 módulos MVP, sin base de datos."""

import ast
from pathlib import Path

import pytest
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from app.core.database import Base
from app.core.modelos_registro import metadata
from app.core.nomenclatura_bd import validar_metadata

RAIZ_MODULOS = Path(__file__).resolve().parents[2] / "app" / "modules"

TABLAS_POR_MODULO = {
    "identidad": {"usuario", "codigoActivacion", "avisoPrivacidad"},
    "personas": {"persona", "estudiante", "personal", "vinculoApoderado"},
    "institucion": {
        "anioLectivo",
        "trimestre",
        "seccion",
        "asignatura",
        "competencia",
        "capacidad",
        "asignacionDocente",
        "solicitudOperativa",
    },
    "matriculas": {"matricula"},
    "evaluacion": {
        "actividad",
        "criterioSesion",
        "resultadoActividad",
        "calificacionCriterio",
        "nivelTrimestre",
        "situacionFinal",
        "observacion",
        "mensaje",
        "respuestaMensaje",
        "lecturaMensaje",
    },
    "asistencia": {"registroAsistencia", "justificacionAsistencia"},
    "reportes": {"libreta", "exportacionDocumento"},
    "seguimiento": {"ultimaVisita"},
    "auditoria": {"eventoAuditoria"},
}

INDICES_ADR_006 = {
    "ixActividadSeccionTrimestreEstado": ("actividad", ["seccionId", "trimestreId", "estado"]),
    "ixResultadoEstudianteEstado": ("resultadoActividad", ["estudianteId", "estado"]),
    "ixNivelTrimestreEstudianteTrimestre": ("nivelTrimestre", ["estudianteId", "trimestreId"]),
    "ixObservacionEstudianteTrimestre": ("observacion", ["estudianteId", "trimestreId"]),
    "ixMensajeSeccionCreadoEn": ("mensaje", ["seccionId", "creadoEn"]),
    "ixAsistenciaEstudianteFecha": ("registroAsistencia", ["estudianteId", "fecha"]),
    "ixAsistenciaSeccionFecha": ("registroAsistencia", ["seccionId", "fecha"]),
    "ixMatriculaSeccionEstado": ("matricula", ["seccionId", "estado"]),
    "ixVinculoApoderado": ("vinculoApoderado", ["apoderadoId", "estudianteId"]),
    "ixVinculoEstudiante": ("vinculoApoderado", ["estudianteId"]),
    "ixAuditoriaTipoOcurridoEn": ("eventoAuditoria", ["tipo", "ocurridoEn"]),
    "ixAuditoriaEntidadId": ("eventoAuditoria", ["entidad", "entidadId"]),
}


def _indice(nombre: str) -> sa.Index:
    for tabla in metadata.tables.values():
        for indice in tabla.indexes:
            if indice.name == nombre:
                return indice
    raise AssertionError(f"No existe el índice {nombre}")


def _tablas_declaradas_en(modulo: str) -> set[str]:
    return {
        mapper.class_.__table__.name
        for mapper in Base.registry.mappers
        if mapper.class_.__module__ == f"app.modules.{modulo}.models"
    }


def test_el_esquema_tiene_32_tablas():
    assert len(metadata.tables) == 32
    assert sum(len(tablas) for tablas in TABLAS_POR_MODULO.values()) == 32


@pytest.mark.parametrize("modulo", sorted(TABLAS_POR_MODULO))
def test_cada_modulo_declara_exactamente_sus_tablas(modulo):
    assert _tablas_declaradas_en(modulo) == TABLAS_POR_MODULO[modulo]


def test_el_esquema_cumple_el_estandar_camel_case_y_pk_uuid():
    assert validar_metadata(metadata) == []


def test_todas_las_pk_son_uuid_con_valor_por_defecto_en_servidor():
    for tabla in metadata.tables.values():
        columna_id = tabla.c.id
        assert isinstance(columna_id.type, sa.Uuid), tabla.name
        assert "gen_random_uuid" in str(columna_id.server_default.arg), tabla.name


@pytest.mark.parametrize("modulo", sorted(TABLAS_POR_MODULO))
def test_ningun_models_importa_los_modelos_de_otro_modulo(modulo):
    arbol = ast.parse((RAIZ_MODULOS / modulo / "models.py").read_text(encoding="utf-8"))
    importados = set()
    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.ImportFrom) and nodo.module:
            importados.add(nodo.module)
        elif isinstance(nodo, ast.Import):
            importados.update(alias.name for alias in nodo.names)

    ajenos = {nombre for nombre in importados if nombre.startswith("app.modules.")}
    assert ajenos == set(), f"{modulo}/models.py importa {ajenos}"


def test_version_optimista_solo_en_tablas_concurrentes():
    con_version = {tabla.name for tabla in metadata.tables.values() if "version" in tabla.c}

    assert con_version == {"trimestre", "resultadoActividad", "nivelTrimestre"}
    for nombre in con_version:
        columna = metadata.tables[nombre].c.version
        assert isinstance(columna.type, sa.Integer)
        assert not columna.nullable
        assert str(columna.server_default.arg) == "1"


@pytest.mark.parametrize("nombre", sorted(INDICES_ADR_006))
def test_indices_estrategicos_adr_006(nombre):
    tabla, columnas = INDICES_ADR_006[nombre]
    indice = _indice(nombre)

    assert indice.table.name == tabla
    assert [columna.name for columna in indice.columns] == columnas


def test_indices_unicos_de_asistencia_diaria_y_vinculo():
    assert _indice("ixAsistenciaEstudianteFecha").unique
    assert _indice("ixVinculoApoderado").unique


def test_indice_parcial_del_pool_sin_seccion():
    indice = _indice("ixMatriculaPool")

    assert indice.table.name == "matricula"
    condicion = indice.dialect_options["postgresql"]["where"]
    assert '"seccionId" IS NULL' in str(condicion.compile(dialect=postgresql.dialect()))


def test_indice_descendente_de_la_bitacora():
    indice = _indice("ixAuditoriaOcurridoEnDesc")

    assert indice.table.name == "eventoAuditoria"
    assert "DESC" in str(indice.expressions[0].compile(dialect=postgresql.dialect()))


def test_bitacora_de_auditoria_append_only_con_snapshot_y_valores_estructurados():
    columnas = metadata.tables["eventoAuditoria"].c

    assert isinstance(columnas.ocurridoEn.type, sa.DateTime) and columnas.ocurridoEn.type.timezone
    assert {"usuarioId", "usuarioNombre", "rol", "tipo", "entidad", "entidadId"} <= set(columnas.keys())
    assert isinstance(columnas.valorAnterior.type, postgresql.JSONB)
    assert isinstance(columnas.valorNuevo.type, postgresql.JSONB)
    assert isinstance(columnas.ipOrigen.type, postgresql.INET)
    assert "actualizadoEn" not in columnas
    assert not columnas.usuarioId.foreign_keys


def test_usuario_guarda_version_de_sesion_para_invalidar_tokens():
    columna = metadata.tables["usuario"].c.versionSesion

    assert isinstance(columna.type, sa.Integer)
    assert not columna.nullable
