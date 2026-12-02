# Spec: asistencia · Requirement: Registro diario de asistencia por sección para el Auxiliar (RF19, HU11, AC04, AC07)
# Spec: asistencia · Requirement: Revisión y resolución de justificaciones escritas por el Auxiliar (RF19, RF20, RF18, AC04)  # noqa: E501
"""Integración de RepositorioAsistenciaBD sobre PostgreSQL 16 real."""

from datetime import UTC, date, datetime

import pytest
from sqlalchemy.exc import IntegrityError

from app.modules.asistencia.models import RegistroAsistencia
from app.modules.asistencia.repository import RepositorioAsistenciaBD
from app.modules.institucion.models import AnioLectivo, Seccion
from tests.fabricas import crear_cuenta

pytestmark = pytest.mark.integracion


def _preparar_seccion_y_estudiante(sesion_bd):
    aux = crear_cuenta(sesion_bd, rol="auxiliar", documento="20045671", nombres="Héctor", apellidos="Palomino Ayala")
    est = crear_cuenta(
        sesion_bd,
        rol="estudiante",
        documento="72458193",
        nombres="Luis Ángel",
        apellidos="Quispe Huamán",
        codigo_siagie="05123487210042",
    )
    apo = crear_cuenta(sesion_bd, rol="apoderado", documento="40871256", nombres="Rosa", apellidos="Huamán Ccori")
    anio = AnioLectivo(anio=2026, fechaInicio=date(2026, 3, 2), fechaFin=date(2026, 12, 18), vigente=True)
    sesion_bd.add(anio)
    sesion_bd.flush()
    seccion = Seccion(anioLectivoId=anio.id, nivel="secundaria", grado=3, letra="B", auxiliarId=aux.personal.id)
    sesion_bd.add(seccion)
    sesion_bd.flush()
    return aux, est, apo, seccion


def test_guardar_registro_diario_es_idempotente_y_consulta_mensual_ordena_por_fecha(sesion_bd):
    aux, est, _, seccion = _preparar_seccion_y_estudiante(sesion_bd)
    repo = RepositorioAsistenciaBD(sesion_bd)

    r1 = repo.guardar_registro_diario(
        estudiante_id=est.estudiante.id,
        seccion_id=seccion.id,
        fecha=date(2026, 11, 10),
        codigo="f",
        registrado_por_id=aux.personal.id,
        observacion="Ausente",
    )
    r1_act = repo.guardar_registro_diario(
        estudiante_id=est.estudiante.id,
        seccion_id=seccion.id,
        fecha=date(2026, 11, 10),
        codigo="t",
        registrado_por_id=aux.personal.id,
        observacion="Llegó tarde",
    )
    repo.guardar_registro_diario(
        estudiante_id=est.estudiante.id,
        seccion_id=seccion.id,
        fecha=date(2026, 11, 2),
        codigo="p",
        registrado_por_id=aux.personal.id,
        observacion=None,
    )

    assert r1.id == r1_act.id
    mes = repo.listar_mes_estudiante(est.estudiante.id, 2026, 11)
    assert [(r.fecha.day, r.codigo) for r in mes] == [(2, "p"), (10, "t")]


def test_indice_unico_impide_duplicado_estudiante_fecha(sesion_bd):
    aux, est, _, seccion = _preparar_seccion_y_estudiante(sesion_bd)
    sesion_bd.add(
        RegistroAsistencia(
            estudianteId=est.estudiante.id,
            seccionId=seccion.id,
            fecha=date(2026, 11, 12),
            codigo="p",
            registradoPorId=aux.personal.id,
        )
    )
    sesion_bd.flush()

    sesion_bd.add(
        RegistroAsistencia(
            estudianteId=est.estudiante.id,
            seccionId=seccion.id,
            fecha=date(2026, 11, 12),
            codigo="t",
            registradoPorId=aux.personal.id,
        )
    )
    with pytest.raises(IntegrityError):
        sesion_bd.flush()
    sesion_bd.rollback()


def test_crear_y_resolver_justificacion_actualiza_codigo_del_registro(sesion_bd):
    aux, est, apo, seccion = _preparar_seccion_y_estudiante(sesion_bd)
    repo = RepositorioAsistenciaBD(sesion_bd)
    reg = repo.guardar_registro_diario(
        estudiante_id=est.estudiante.id,
        seccion_id=seccion.id,
        fecha=date(2026, 11, 4),
        codigo="f",
        registrado_por_id=aux.personal.id,
        observacion=None,
    )

    just = repo.crear_justificacion(
        registro_id=reg.id,
        estudiante_id=est.estudiante.id,
        solicitante_id=apo.usuario.id,
        motivo="Salud: control médico",
    )
    assert just.estado == "enRevision"
    assert len(repo.listar_justificaciones_seccion(seccion.id)) == 1

    just_act, reg_act = repo.actualizar_resolucion_justificacion(
        justificacion_id=just.id,
        nuevo_estado="aprobada",
        nuevo_codigo_registro="fj",
        respuesta="Constancia verificada.",
        resuelta_por_id=aux.usuario.id,
        resuelta_en=datetime(2026, 11, 5, 14, 0, tzinfo=UTC),
    )
    assert just_act.estado == "aprobada"
    assert reg_act.codigo == "fj"
