# Spec: institucion · Requirement: Persistencia relacional del catálogo escolar, trimestres y solicitudes operativas (RF03, RF04, RF05, RF18, ADR-008)  # noqa: E501
"""Pruebas de integración del repositorio de institución sobre PostgreSQL 16 real."""

from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from app.modules.institucion.models import (
    AnioLectivo,
    Asignatura,
    Capacidad,
    Competencia,
    SolicitudOperativa,
    Trimestre,
)
from app.modules.institucion.repository import RepositorioInstitucionBD
from tests.fabricas import crear_cuenta

pytestmark = pytest.mark.integracion


@pytest.fixture
def repositorio(sesion_bd: Session) -> RepositorioInstitucionBD:
    return RepositorioInstitucionBD(sesion_bd)


def test_anio_vigente_y_actualizacion_optimista_de_trimestre(
    repositorio: RepositorioInstitucionBD,
    sesion_bd: Session,
) -> None:
    anio = AnioLectivo(
        anio=2026,
        fechaInicio=date(2026, 3, 9),
        fechaFin=date(2026, 12, 18),
        vigente=True,
    )
    sesion_bd.add(anio)
    sesion_bd.flush()

    t1 = Trimestre(
        anioLectivoId=anio.id,
        numero=1,
        nombre="I Trimestre",
        fechaInicio=date(2026, 3, 9),
        fechaFin=date(2026, 5, 29),
        estado="cerrado",
        libretaPublicada=True,
        version=1,
    )
    t3 = Trimestre(
        anioLectivoId=anio.id,
        numero=3,
        nombre="III Trimestre",
        fechaInicio=date(2026, 9, 14),
        fechaFin=date(2026, 12, 18),
        estado="enEvaluacion",
        libretaPublicada=False,
        version=1,
    )
    sesion_bd.add_all([t3, t1])
    sesion_bd.flush()

    vigente = repositorio.obtener_anio_vigente()
    assert vigente is not None and vigente.id == anio.id
    assert [t.numero for t in repositorio.listar_trimestres(anio.id)] == [1, 3]

    actualizado = repositorio.actualizar_trimestre_optimista(
        t3.id,
        1,
        estado="cierrePreliminar",
    )
    assert actualizado is not None
    assert actualizado.estado == "cierrePreliminar"
    assert actualizado.version == 2

    # Versión obsoleta debe afectar 0 filas y devolver None sin sobrescribir
    conflicto = repositorio.actualizar_trimestre_optimista(
        t3.id,
        1,
        estado="cerrado",
    )
    assert conflicto is None
    vigente_t3 = repositorio.obtener_trimestre_por_numero(anio.id, 3)
    assert vigente_t3 is not None
    assert vigente_t3.estado == "cierrePreliminar"
    assert vigente_t3.version == 2


def test_crud_secciones_asignaciones_y_secciones_de_personal(
    repositorio: RepositorioInstitucionBD,
    sesion_bd: Session,
) -> None:
    anio = AnioLectivo(
        anio=2026,
        fechaInicio=date(2026, 3, 9),
        fechaFin=date(2026, 12, 18),
        vigente=True,
    )
    sesion_bd.add(anio)
    sesion_bd.flush()

    doc_tutor = crear_cuenta(sesion_bd, rol="docente", documento="41257836", nombres="Julio", apellidos="Gamboa Rojas")
    doc_suplente = crear_cuenta(
        sesion_bd, rol="docente", documento="42257837", nombres="Lucía", apellidos="Tineo Prado"
    )
    auxiliar = crear_cuenta(
        sesion_bd, rol="auxiliar", documento="43257838", nombres="Héctor", apellidos="Palomino Ayala"
    )
    assert doc_tutor.personal is not None
    assert doc_suplente.personal is not None
    assert auxiliar.personal is not None

    sec = repositorio.crear_seccion(
        anio_lectivo_id=anio.id,
        nivel="secundaria",
        grado=3,
        letra="B",
        tutor_id=doc_tutor.personal.id,
        auxiliar_id=auxiliar.personal.id,
    )
    assert len(repositorio.listar_secciones(anio.id, nivel="secundaria", grado=3)) == 1
    assert len(repositorio.obtener_secciones_por_ids([sec.id])) == 1

    asig = Asignatura(nombre="Matemática", nivel="secundaria")
    sesion_bd.add(asig)
    sesion_bd.flush()

    guardada = repositorio.guardar_asignacion(
        seccion_id=sec.id,
        asignatura_id=asig.id,
        titular_id=doc_tutor.personal.id,
        suplente_id=None,
    )
    actualizada = repositorio.guardar_asignacion(
        seccion_id=sec.id,
        asignatura_id=asig.id,
        titular_id=doc_tutor.personal.id,
        suplente_id=doc_suplente.personal.id,
    )
    assert guardada.id == actualizada.id
    assert actualizada.suplenteId == doc_suplente.personal.id

    # Tanto tutor/titular como suplente ven la sección asignada
    assert [s.id for s in repositorio.secciones_de_personal(anio.id, doc_tutor.personal.id)] == [sec.id]
    assert [s.id for s in repositorio.secciones_de_personal(anio.id, doc_suplente.personal.id)] == [sec.id]

    repositorio.actualizar_seccion(sec.id, tutorId=doc_suplente.personal.id)
    assert repositorio.obtener_seccion(sec.id).tutorId == doc_suplente.personal.id  # type: ignore[union-attr]

    assert repositorio.eliminar_asignaciones_de_seccion(sec.id) == 1
    assert repositorio.eliminar_seccion(sec.id) is True
    assert repositorio.obtener_seccion(sec.id) is None


def test_catalogo_cneb_capacidades_y_bandeja_solicitudes(
    repositorio: RepositorioInstitucionBD,
    sesion_bd: Session,
) -> None:
    admin = crear_cuenta(sesion_bd, rol="administrador", documento="10456723", nombres="Marco", apellidos="Ayala Sulca")
    asig = Asignatura(nombre="Comunicación", nivel="primaria")
    sesion_bd.add(asig)
    sesion_bd.flush()

    c2 = Competencia(asignaturaId=asig.id, codigo="C2", nombre="Lee textos", esTransversal=False, orden=2)
    c1 = Competencia(asignaturaId=asig.id, codigo="C1", nombre="Se comunica", esTransversal=False, orden=1)
    ct1 = Competencia(asignaturaId=None, codigo="CT1", nombre="Entornos TIC", esTransversal=True, orden=1)
    sesion_bd.add_all([c2, c1, ct1])
    sesion_bd.flush()

    cap1 = Capacidad(competenciaId=c1.id, nombre="Obtiene información", orden=1)
    sesion_bd.add(cap1)
    sesion_bd.flush()

    assert [a.nombre for a in repositorio.listar_asignaturas(nivel="primaria")] == ["Comunicación"]
    assert [c.codigo for c in repositorio.listar_competencias(asignatura_ids=[asig.id])] == ["C1", "C2"]
    assert [c.codigo for c in repositorio.listar_competencias(solo_transversales=True)] == ["CT1"]
    assert [cap.nombre for cap in repositorio.listar_capacidades([c1.id])] == ["Obtiene información"]

    base = datetime(2026, 11, 12, 10, 0, tzinfo=UTC)
    s_atendida = SolicitudOperativa(
        tipo="catalogo",
        remitenteId=admin.usuario.id,
        remitenteNombre="Secretaría",
        asunto="Atendida reciente",
        detalle="Detalle",
        atendida=True,
        creadoEn=base + timedelta(hours=2),
    )
    s_pend_vieja = SolicitudOperativa(
        tipo="cuenta",
        remitenteId=admin.usuario.id,
        remitenteNombre="Secretaría",
        asunto="Pendiente antigua",
        detalle="Detalle",
        atendida=False,
        creadoEn=base,
    )
    s_pend_nueva = SolicitudOperativa(
        tipo="reapertura",
        remitenteId=admin.usuario.id,
        remitenteNombre="Dirección",
        asunto="Pendiente nueva",
        detalle="Detalle",
        atendida=False,
        creadoEn=base + timedelta(hours=1),
    )
    sesion_bd.add_all([s_atendida, s_pend_vieja, s_pend_nueva])
    sesion_bd.flush()

    ordenadas = repositorio.listar_solicitudes()
    assert [s.id for s in ordenadas] == [s_pend_nueva.id, s_pend_vieja.id, s_atendida.id]

    marcada = repositorio.marcar_solicitud_atendida(
        s_pend_vieja.id,
        atendida_por_id=admin.usuario.id,
        atendida_en=base + timedelta(hours=3),
    )
    assert marcada is not None
    assert marcada.atendida is True
    assert marcada.leida is False
    assert marcada.atendidaPorId == admin.usuario.id
