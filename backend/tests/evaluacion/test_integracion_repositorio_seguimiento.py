# Spec: evaluacion · Requirement: Pertenencia docente por sección y persistencia de hilos de mensajes (RF04, RF24, RF25, DA05)  # noqa: E501
# Spec: evaluacion · Requirement: Bloqueo optimista y auditoría de correcciones publicadas (RF18, RF23, ADR-005)
"""Integración de RepositorioEvaluacionBD sobre PostgreSQL 16 real."""

from datetime import UTC, date, datetime

import pytest

from app.modules.evaluacion.repository import RepositorioEvaluacionBD
from app.modules.institucion.models import AnioLectivo, Asignatura, Competencia, Seccion, Trimestre
from tests.fabricas import crear_cuenta

pytestmark = pytest.mark.integracion


def _preparar_base(sesion_bd):
    doc = crear_cuenta(sesion_bd, rol="docente", documento="41257836", nombres="Julio", apellidos="Gamboa Rojas")
    est = crear_cuenta(
        sesion_bd,
        rol="estudiante",
        documento="72458193",
        nombres="Luis Ángel",
        apellidos="Quispe Huamán",
        codigo_siagie="05123487210042",
    )
    anio = AnioLectivo(anio=2026, fechaInicio=date(2026, 3, 2), fechaFin=date(2026, 12, 18), vigente=True)
    sesion_bd.add(anio)
    sesion_bd.flush()
    trim = Trimestre(
        anioLectivoId=anio.id,
        numero=3,
        nombre="III Trimestre",
        fechaInicio=date(2026, 9, 21),
        fechaFin=date(2026, 12, 18),
        estado="enEvaluacion",
    )
    sec = Seccion(anioLectivoId=anio.id, nivel="secundaria", grado=3, letra="B", tutorId=doc.personal.id)
    asig = Asignatura(nombre="Matemática", nivel="secundaria")
    sesion_bd.add_all([trim, sec, asig])
    sesion_bd.flush()
    comp = Competencia(asignaturaId=asig.id, codigo="M1", nombre="Resuelve problemas de cantidad", esTransversal=False)
    sesion_bd.add(comp)
    sesion_bd.flush()
    return doc, est, anio, trim, sec, asig, comp


def test_repositorio_persiste_sesion_criterios_resultados_observaciones_e_hilos(sesion_bd):
    doc, est, _, trim, sec, asig, comp = _preparar_base(sesion_bd)
    repo = RepositorioEvaluacionBD(sesion_bd)
    ahora = datetime(2026, 11, 12, 12, 0, tzinfo=UTC)

    act = repo.crear_actividad(
        seccionId=sec.id,
        asignaturaId=asig.id,
        trimestreId=trim.id,
        docenteId=doc.personal.id,
        competenciaId=comp.id,
        tipo="sesionClase",
        titulo="Sesión 16",
        descripcion="Ficha",
        fechaActividad=date(2026, 11, 12),
        estado="borrador",
    )
    crits = repo.crear_criterios_sesion(act.id, [("K1", None), ("K2", None), ("K3", None), ("K4", None)])
    assert len(crits) == 4

    res = repo.guardar_resultado_actividad(
        actividad_id=act.id,
        estudiante_id=est.estudiante.id,
        estado="calificado",
        nivel="a",
        comentario="Buen trabajo",
        calificado_en=ahora,
    )
    repo.guardar_calificaciones_criterio(res.id, [(c.id, "a") for c in crits])
    assert len(repo.listar_calificaciones_criterio_por_resultados([res.id])) == 4

    # Bloqueo optimista sobre resultadoActividad
    act_ok = repo.actualizar_resultado_optimista(res.id, 1, nivel="ad", comentario="Sobresaliente", calificado_en=ahora)
    assert act_ok is not None and act_ok.version == 2
    assert repo.actualizar_resultado_optimista(res.id, 1, nivel="b", comentario="Obsoleto", calificado_en=ahora) is None

    # Observaciones, mensajes, lecturas idempotentes y respuestas
    obs = repo.crear_observacion(
        estudianteId=est.estudiante.id,
        seccionId=sec.id,
        trimestreId=trim.id,
        docenteId=doc.personal.id,
        tipo="positiva",
        descripcion="Participó activamente.",
        estado="publicada",
        publicadaEn=ahora,
    )
    assert len(repo.listar_observaciones_seccion(sec.id, trim.id)) == 1 and obs.id

    msg = repo.crear_mensaje(
        seccionId=sec.id,
        autorId=doc.usuario.id,
        estudianteId=est.estudiante.id,
        tipo="tarea",
        asunto="Práctica",
        cuerpo="Revisar ejercicios.",
        estado="publicada",
        publicadoEn=ahora,
    )
    repo.confirmar_lectura(msg.id, est.usuario.id, ahora)
    repo.confirmar_lectura(msg.id, est.usuario.id, ahora)
    assert repo.listar_lecturas_usuario(est.usuario.id, [msg.id]) == {msg.id}

    resp = repo.crear_respuesta_mensaje(mensaje_id=msg.id, autor_id=est.usuario.id, cuerpo="Recibido", creado_en=ahora)
    assert len(repo.listar_respuestas_mensajes([msg.id])) == 1 and resp.id
