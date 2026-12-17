# Spec: identidad · Requirement: Autenticación en servidor con contraseña verificada y sesión en cookie segura (RF14, AC04)  # noqa: E501
# Spec: auditoria · Requirement: Bitácora append-only en PostgreSQL y lectura filtrada por Dirección (RF18, RF29, ADR-005)  # noqa: E501
# Spec: institucion · Requirement: Persistencia de año lectivo, trimestres, catálogo CNEB, secciones y solicitudes (RF03, RF04, RF05, RF27, RF30, RF31)  # noqa: E501
# Spec: matriculas · Requirement: Persistencia de nómina vigente y permisos de Secretaría Académica (RF21, RF18, AC04)
"""Pruebas unitarias e integración de la semilla de desarrollo idempotente (2026)."""

import re

import pytest
from sqlalchemy import func, select

from app.core.seguridad import verificar_contrasena
from app.modules.asistencia.models import JustificacionAsistencia, RegistroAsistencia
from app.modules.auditoria.models import EventoAuditoria
from app.modules.auditoria.reglas import TIPOS_EVENTO_AUDITORIA
from app.modules.evaluacion.models import Actividad, Mensaje, NivelTrimestre
from app.modules.identidad.models import AvisoPrivacidad, Usuario
from app.modules.institucion.models import (
    AnioLectivo,
    AsignacionDocente,
    Asignatura,
    Capacidad,
    Competencia,
    Seccion,
    SolicitudOperativa,
    Trimestre,
)
from app.modules.matriculas.models import Matricula
from app.modules.personas.models import VinculoApoderado
from migrations.datos.cneb_2016 import AREAS_CNEB, COMPETENCIAS_TRANSVERSALES
from scripts.semilla_desarrollo import (
    AREAS_SEMILLA,
    CUENTAS_DEMO,
    EVENTOS_AUDITORIA_DEMO,
    MATRICULAS_DEMO,
    SECCIONES_DEMO,
    SOLICITUDES_DEMO,
    es_url_local,
    sembrar,
)


def test_definiciones_semilla_son_consistentes_con_reglas():
    cuentas_por_doc = {c.documento: c for c in CUENTAS_DEMO}
    estudiantes_pool = [m for m in MATRICULAS_DEMO if m.seccion is None]

    assert len(estudiantes_pool) >= 2
    for cuenta in CUENTAS_DEMO:
        assert re.fullmatch(r"\d{8}", cuenta.documento)
        if cuenta.rol == "estudiante":
            assert cuenta.codigo_siagie and re.fullmatch(r"\d{14}", cuenta.codigo_siagie)
    for m in MATRICULAS_DEMO:
        assert cuentas_por_doc[m.documento_estudiante].rol == "estudiante"
    for sec in SECCIONES_DEMO:
        assert "A" <= sec.letra <= "P"
    catalogo = {(area.nivel, area.nombre) for area in AREAS_CNEB}
    assert set(AREAS_SEMILLA) <= catalogo
    for sec in SECCIONES_DEMO:
        assert any(nivel == sec.nivel for nivel, _ in AREAS_SEMILLA)
    assert len(SOLICITUDES_DEMO) >= 2
    assert len(EVENTOS_AUDITORIA_DEMO) >= 1
    assert all(ev.tipo in TIPOS_EVENTO_AUDITORIA and ev.tipo != "Todos" for ev in EVENTOS_AUDITORIA_DEMO)


@pytest.mark.integracion
def test_sembrar_crea_cuentas_vinculos_y_aviso(sesion_bd_con_catalogo):
    sesion_bd = sesion_bd_con_catalogo
    resumen = sembrar(sesion_bd, contrasena="Portal2026!")

    usuarios = {u.documento: u for u in sesion_bd.scalars(select(Usuario))}
    assert set(usuarios) == {cuenta.documento for cuenta in CUENTAS_DEMO}
    assert usuarios["10456723"].rol == "administrador"
    assert usuarios["10456723"].estado == "activa"
    assert verificar_contrasena(usuarios["40871256"].hashContrasena, "Portal2026!")
    assert usuarios["45876102"].estado == "pendiente"
    assert len(resumen.codigos_pendientes["45876102"]) == 6
    assert sesion_bd.scalar(select(func.count()).select_from(VinculoApoderado)) == 2
    assert sesion_bd.scalar(select(AvisoPrivacidad.numeroVersion)) == "2026.1"

    anio = sesion_bd.scalar(select(AnioLectivo).where(AnioLectivo.anio == 2026))
    assert anio is not None and anio.vigente is True

    trimestres = list(sesion_bd.scalars(select(Trimestre).order_by(Trimestre.numero)))
    assert [(t.numero, t.estado, t.libretaPublicada) for t in trimestres] == [
        (1, "cerrado", True),
        (2, "cerrado", True),
        (3, "enEvaluacion", False),
    ]
    # La semilla usa el catálogo oficial que carga la migración y no le agrega áreas ni competencias.
    assert sesion_bd.scalar(select(func.count()).select_from(Asignatura)) == len(AREAS_CNEB)
    assert sesion_bd.scalar(
        select(func.count())
        .select_from(Competencia)
        .where(Competencia.esTransversal.is_(True), Competencia.asignaturaId.is_(None))
    ) == len(COMPETENCIAS_TRANSVERSALES)
    assert sesion_bd.scalar(select(func.count()).select_from(Capacidad)) >= len(AREAS_CNEB)
    assert sesion_bd.scalar(select(func.count()).select_from(Seccion)) == len(SECCIONES_DEMO)
    assert sesion_bd.scalar(select(func.count()).select_from(AsignacionDocente)) >= 1
    assert sesion_bd.scalar(select(func.count()).select_from(Matricula)) == len(MATRICULAS_DEMO)
    assert sesion_bd.scalar(select(func.count()).select_from(Matricula).where(Matricula.seccionId.is_(None))) >= 2
    assert sesion_bd.scalar(select(func.count()).select_from(SolicitudOperativa)) == len(SOLICITUDES_DEMO)
    assert sesion_bd.scalar(select(func.count()).select_from(EventoAuditoria)) == len(EVENTOS_AUDITORIA_DEMO)
    assert sesion_bd.scalar(select(func.count()).select_from(RegistroAsistencia)) == 2
    assert sesion_bd.scalar(select(func.count()).select_from(JustificacionAsistencia)) == 1
    assert sesion_bd.scalar(select(func.count()).select_from(Actividad)) == 2
    assert sesion_bd.scalar(select(func.count()).select_from(NivelTrimestre)) == 2
    assert sesion_bd.scalar(select(func.count()).select_from(Mensaje)) == 1


@pytest.mark.integracion
def test_sembrar_dos_veces_no_duplica(sesion_bd_con_catalogo):
    sesion_bd = sesion_bd_con_catalogo
    sembrar(sesion_bd, contrasena="Portal2026!")
    segundo = sembrar(sesion_bd, contrasena="Portal2026!")

    assert sesion_bd.scalar(select(func.count()).select_from(Usuario)) == len(CUENTAS_DEMO)
    assert sesion_bd.scalar(select(func.count()).select_from(VinculoApoderado)) == 2
    assert sesion_bd.scalar(select(func.count()).select_from(AnioLectivo)) == 1
    assert sesion_bd.scalar(select(func.count()).select_from(Trimestre)) == 3
    assert sesion_bd.scalar(select(func.count()).select_from(Asignatura)) == len(AREAS_CNEB)
    assert sesion_bd.scalar(select(func.count()).select_from(Seccion)) == len(SECCIONES_DEMO)
    assert sesion_bd.scalar(select(func.count()).select_from(Matricula)) == len(MATRICULAS_DEMO)
    assert sesion_bd.scalar(select(func.count()).select_from(SolicitudOperativa)) == len(SOLICITUDES_DEMO)
    assert sesion_bd.scalar(select(func.count()).select_from(EventoAuditoria)) == len(EVENTOS_AUDITORIA_DEMO)
    assert sesion_bd.scalar(select(func.count()).select_from(RegistroAsistencia)) == 2
    assert sesion_bd.scalar(select(func.count()).select_from(JustificacionAsistencia)) == 1
    assert sesion_bd.scalar(select(func.count()).select_from(Actividad)) == 2
    assert sesion_bd.scalar(select(func.count()).select_from(NivelTrimestre)) == 2
    assert sesion_bd.scalar(select(func.count()).select_from(Mensaje)) == 1
    assert segundo.creadas == 0
    assert segundo.codigos_pendientes == {}


@pytest.mark.integracion
def test_sembrar_sin_catalogo_migrado_falla_con_mensaje_claro(sesion_bd):
    with pytest.raises(RuntimeError, match="alembic upgrade head"):
        sembrar(sesion_bd, contrasena="Portal2026!")


@pytest.mark.parametrize(
    ("url", "esperado"),
    [
        ("postgresql+psycopg://portalMigrador:x@localhost:5433/portal", True),
        ("postgresql+psycopg://portalMigrador:x@127.0.0.1:5432/portal", True),
        ("postgresql+psycopg://app:x@10.0.0.5:5432/portal", False),
        ("postgresql+psycopg://app:x@/portal?host=/cloudsql/proyecto:region:instancia", False),
    ],
)
def test_solo_se_permite_sembrar_en_bases_locales(url, esperado):
    assert es_url_local(url) is esperado
