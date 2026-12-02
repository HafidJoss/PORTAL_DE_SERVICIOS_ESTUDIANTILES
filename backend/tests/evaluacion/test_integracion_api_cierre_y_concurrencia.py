# Spec: evaluacion · Requirement: Bloqueo optimista y auditoría de correcciones publicadas (RF18, RF23, ADR-005)
# Spec: evaluacion · Requirement: Cierre de trimestre, cierre anual y cálculo de situación final (RF05, RF08, RF28, ADR-009)  # noqa: E501
"""Pruebas de integración HTTP de concurrencia optimista (409), auditoría (RF18) y cierre trimestral/anual (ADR-009)."""

import uuid
from datetime import UTC, date, datetime

import pytest
from sqlalchemy import select

from app.core.cola_tareas import ColaTareasMemoria, registrar_cola_tareas
from app.modules.auditoria.models import EventoAuditoria
from app.modules.evaluacion.dependencies import obtener_personal_docente, obtener_servicio_evaluacion
from app.modules.evaluacion.models import Actividad, NivelTrimestre, ResultadoActividad, SituacionFinal
from app.modules.evaluacion.service import ServicioEvaluacion
from app.modules.identidad.dependencies import obtener_usuario_actual
from app.modules.institucion.models import AnioLectivo, Asignatura, Competencia, Seccion, Trimestre
from app.modules.matriculas.models import Matricula
from app.modules.matriculas.service import EstudianteActivoSeccion
from tests.conftest import crear_app_prueba, crear_cliente, iniciar_sesion
from tests.evaluacion.test_unitario_servicio_seguimiento import (
    AuditoriaEvaluacionFalsa,
    InstitucionEvaluacionFalsa,
    MatriculasEvaluacionFalsa,
    RepoEvaluacionFalso,
)
from tests.fabricas import CONTRASENA_PRUEBA, crear_cuenta


def test_api_concurrencia_optimista_409_auditoria_cierre_anual_y_situacion_manual():
    repo = RepoEvaluacionFalso()
    inst = InstitucionEvaluacionFalsa(estado_t3="cierrePreliminar")
    aud = AuditoriaEvaluacionFalsa()
    cola = ColaTareasMemoria()
    personal_id = uuid.uuid4()
    est1 = EstudianteActivoSeccion(uuid.uuid4(), "Luis Ángel Quispe Huamán", "72458193", "05123487210042")
    servicio = ServicioEvaluacion(
        repo,
        institucion=inst,
        matriculas=MatriculasEvaluacionFalsa(inst.sec_id, [est1]),
        auditoria=aud,
        cola_tareas=cola,
        nombre_actor=lambda u: "Marco Ayala Sulca",
    )

    act = repo.crear_actividad(
        seccionId=inst.sec_id,
        asignaturaId=inst.asig_id,
        trimestreId=inst.t3.id,
        docenteId=personal_id,
        competenciaId=inst.comp1_id,
        tipo="trabajo",
        titulo="Práctica 1",
        descripcion="",
        fechaActividad=date(2026, 11, 10),
        estado="publicada",
    )
    res = repo.guardar_resultado_actividad(
        actividad_id=act.id,
        estudiante_id=est1.estudiante_id,
        estado="calificado",
        nivel="b",
        comentario="Inicial",
        calificado_en=datetime(2026, 11, 10, 10, 0, tzinfo=UTC),
    )
    niv = repo.guardar_nivel_trimestre(
        estudiante_id=est1.estudiante_id,
        competencia_id=inst.comp1_id,
        trimestre_id=inst.t3.id,
        seccion_id=inst.sec_id,
        nivel_sugerido="a",
        nivel="a",
        conclusion="",
        estado="publicada",
        confirmado_por_id=personal_id,
        confirmado_en=datetime(2026, 12, 10, 10, 0, tzinfo=UTC),
    )

    app_doc = crear_app_prueba(rol="docente")
    app_doc.dependency_overrides[obtener_servicio_evaluacion] = lambda: servicio
    app_doc.dependency_overrides[obtener_personal_docente] = lambda: (
        app_doc.dependency_overrides[obtener_usuario_actual](),
        personal_id,
    )
    cli_doc = crear_cliente(app_doc)

    # 1. Primera actualización con version=1 -> 200 (version=2); segunda obsoleta version=1 -> 409
    r_ok = cli_doc.patch(
        f"/api/v1/evaluacion/resultados/{res.id}",
        json={"nivel": "A", "comentario": "Corregido", "version": 1},
        headers={"X-Forwarded-For": "181.65.22.14"},
    )
    assert r_ok.status_code == 200 and r_ok.json()["version"] == 2
    r_conflicto = cli_doc.patch(
        f"/api/v1/evaluacion/resultados/{res.id}",
        json={"nivel": "AD", "comentario": "Obsoleto", "version": 1},
    )
    assert r_conflicto.status_code == 409

    n_ok = cli_doc.patch(
        f"/api/v1/evaluacion/niveles/{niv.id}",
        json={"nivel": "AD", "conclusion": "Logro destacado.", "version": 1},
        headers={"X-Forwarded-For": "181.65.22.14"},
    )
    assert n_ok.status_code == 200 and n_ok.json()["version"] == 2
    n_conflicto = cli_doc.patch(
        f"/api/v1/evaluacion/niveles/{niv.id}",
        json={"nivel": "B", "conclusion": "", "version": 1},
    )
    assert n_conflicto.status_code == 409
    assert len(aud.eventos) == 2

    # 2. Cierre trimestral (T3) por Administrador -> calcula PRO y encola lote
    app_admin = crear_app_prueba(rol="administrador")
    app_admin.dependency_overrides[obtener_servicio_evaluacion] = lambda: servicio
    cli_admin = crear_cliente(app_admin)

    cierre = cli_admin.post("/api/v1/evaluacion/trimestres/3/cerrar", json={"version": 1})
    assert cierre.status_code == 200
    assert cierre.json()["estado"] == "Cerrado"
    assert cierre.json()["situaciones_calculadas"] == 1
    assert len(cola.tareas) == 1

    # 3. Decisión manual con sustento insuficiente (422) y válida (200 + auditoría)
    bad = cli_admin.put(
        f"/api/v1/evaluacion/estudiantes/{est1.estudiante_id}/situacion-final",
        json={"codigo": "RR", "sustento": "Corto"},
    )
    assert bad.status_code == 422

    ok_manual = cli_admin.put(
        f"/api/v1/evaluacion/estudiantes/{est1.estudiante_id}/situacion-final",
        json={"codigo": "RR", "sustento": "Resolución directoral por recuperación pedagógica excepcional."},
    )
    assert ok_manual.status_code == 200 and ok_manual.json()["es_manual"] is True


@pytest.mark.integracion
def test_bd_concurrencia_409_auditoria_y_cierre_trimestre_post_commit(app_bd, sesion_bd):
    crear_cuenta(sesion_bd, rol="administrador", documento="10456723", nombres="Marco", apellidos="Ayala Sulca")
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
    t3 = Trimestre(
        anioLectivoId=anio.id,
        numero=3,
        nombre="III Trimestre",
        fechaInicio=date(2026, 9, 21),
        fechaFin=date(2026, 12, 18),
        estado="cierrePreliminar",
    )
    sec = Seccion(anioLectivoId=anio.id, nivel="secundaria", grado=3, letra="B", tutorId=doc.personal.id)
    asig = Asignatura(nombre="Matemática", nivel="secundaria")
    sesion_bd.add_all([t3, sec, asig])
    sesion_bd.flush()
    comp = Competencia(asignaturaId=asig.id, codigo="M1", nombre="Resuelve problemas de cantidad", esTransversal=False)
    sesion_bd.add(comp)
    sesion_bd.flush()
    sesion_bd.add(
        Matricula(estudianteId=est.estudiante.id, anioLectivoId=anio.id, seccionId=sec.id, nivel="secundaria", grado=3)
    )
    niv = NivelTrimestre(
        estudianteId=est.estudiante.id,
        competenciaId=comp.id,
        trimestreId=t3.id,
        seccionId=sec.id,
        nivelSugerido="a",
        nivel="a",
        estado="publicada",
        confirmadoPorId=doc.personal.id,
    )
    act = Actividad(
        seccionId=sec.id,
        asignaturaId=asig.id,
        trimestreId=t3.id,
        docenteId=doc.personal.id,
        competenciaId=comp.id,
        tipo="trabajo",
        titulo="Evaluación final",
        fechaActividad=date(2026, 12, 1),
        estado="publicada",
    )
    sesion_bd.add_all([niv, act])
    sesion_bd.flush()
    res = ResultadoActividad(actividadId=act.id, estudianteId=est.estudiante.id, estado="calificado", nivel="b")
    sesion_bd.add(res)
    sesion_bd.flush()

    cola = ColaTareasMemoria()
    registrar_cola_tareas(cola)
    try:
        cli_doc = crear_cliente(app_bd)
        assert iniciar_sesion(cli_doc, "41257836", CONTRASENA_PRUEBA).status_code == 200
        assert (
            cli_doc.patch(
                f"/api/v1/evaluacion/resultados/{res.id}",
                json={"nivel": "A", "comentario": "Actualizado", "version": 1},
                headers={"X-Forwarded-For": "181.65.22.14"},
            ).status_code
            == 200
        )
        assert (
            cli_doc.patch(
                f"/api/v1/evaluacion/resultados/{res.id}",
                json={"nivel": "AD", "comentario": "Obsoleto", "version": 1},
            ).status_code
            == 409
        )

        cli_admin = crear_cliente(app_bd)
        assert iniciar_sesion(cli_admin, "10456723", CONTRASENA_PRUEBA).status_code == 200
        cierre = cli_admin.post("/api/v1/evaluacion/trimestres/3/cerrar", json={"version": 1})
        assert cierre.status_code == 200
        assert len(cola.tareas) == 1
        assert (
            sesion_bd.scalar(select(SituacionFinal).where(SituacionFinal.estudianteId == est.estudiante.id)).codigo
            == "pro"
        )
        assert len(list(sesion_bd.scalars(select(EventoAuditoria)))) >= 2
    finally:
        registrar_cola_tareas(None)
