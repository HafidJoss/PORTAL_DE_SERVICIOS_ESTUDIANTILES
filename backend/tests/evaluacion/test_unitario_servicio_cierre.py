# Spec: evaluacion · Requirement: Bloqueo optimista y auditoría de correcciones publicadas (RF18, RF23, ADR-005)
# Spec: evaluacion · Requirement: Cierre de trimestre, cierre anual y cálculo de situación final (RF05, RF08, RF28, ADR-009)
"""Pruebas unitarias de cierre trimestral/anual, concurrencia optimista, auditoría y ColaTareas (sin BD)."""

import uuid
from datetime import UTC, date, datetime

import pytest

from app.core.cola_tareas import ColaTareasMemoria
from app.modules.evaluacion.exceptions import ConflictoVersionError, PeriodoCerradoError, ValidacionCnebError
from app.modules.evaluacion.models import SituacionFinal
from app.modules.evaluacion.schemas import (
    ActualizarNivelTrimestreIn,
    ActualizarResultadoIn,
    CerrarTrimestreIn,
    ConfirmarCierreIn,
    FilaCierreIn,
    SituacionFinalManualIn,
)
from app.modules.evaluacion.service import ServicioEvaluacion
from tests.evaluacion.test_unitario_servicio_seguimiento import (
    AuditoriaEvaluacionFalsa,
    InstitucionEvaluacionFalsa,
    MatriculasEvaluacionFalsa,
    RepoEvaluacionFalso,
    _actor,
)
from app.modules.matriculas.service import EstudianteActivoSeccion


def _escenario_cierre(*, estado_t3: str = "cierrePreliminar"):
    repo = RepoEvaluacionFalso()
    inst = InstitucionEvaluacionFalsa(estado_t3=estado_t3)
    est1 = EstudianteActivoSeccion(uuid.uuid4(), "Luis Ángel Quispe Huamán", "72458193", "05123487210042")
    est2 = EstudianteActivoSeccion(uuid.uuid4(), "Sofía Quispe Huamán", "78120046", "05123487210187")
    mat = MatriculasEvaluacionFalsa(inst.sec_id, [est1, est2])
    aud = AuditoriaEvaluacionFalsa()
    cola = ColaTareasMemoria()
    servicio = ServicioEvaluacion(
        repo,
        institucion=inst,
        matriculas=mat,
        auditoria=aud,
        cola_tareas=cola,
        nombre_actor=lambda u: "Marco Ayala Sulca",
        reloj=lambda: datetime(2026, 12, 18, 12, 0, tzinfo=UTC),
    )
    return servicio, repo, inst, aud, cola, est1, est2


def test_modelo_situacion_final_incluye_es_manual_y_decidida_por_id():
    columnas = SituacionFinal.__table__.columns
    assert "esManual" in columnas
    assert "decididaPorId" in columnas


def test_bloqueo_optimista_y_auditoria_al_corregir_resultado_y_nivel_publicados():
    servicio, repo, inst, aud, _, est1, _ = _escenario_cierre(estado_t3="enEvaluacion")
    docente = _actor("docente")
    personal_id = uuid.uuid4()

    act = repo.crear_actividad(
        seccionId=inst.sec_id,
        asignaturaId=inst.asig_id,
        trimestreId=inst.t3.id,
        docenteId=personal_id,
        competenciaId=inst.comp1_id,
        tipo="trabajo",
        titulo="Práctica calificada",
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
        calificado_en=datetime(2026, 11, 11, 10, 0, tzinfo=UTC),
    )
    assert res.version == 1

    actualizado = servicio.actualizar_resultado_optimista(
        docente,
        resultado_id=res.id,
        datos=ActualizarResultadoIn(nivel="A", comentario="Recalificado tras revisión", version=1),
        ip="181.65.22.14",
    )
    assert actualizado.version == 2
    assert actualizado.nivel == "A"
    assert len(aud.eventos) == 1
    assert aud.eventos[0]["antes"] == "B" and aud.eventos[0]["despues"] == "A"

    with pytest.raises(ConflictoVersionError) as exc:
        servicio.actualizar_resultado_optimista(
            docente,
            resultado_id=res.id,
            datos=ActualizarResultadoIn(nivel="AD", comentario="Obsoleto", version=1),
            ip="181.65.22.14",
        )
    assert exc.value.estado_http == 409

    nivel = repo.guardar_nivel_trimestre(
        estudiante_id=est1.estudiante_id,
        competencia_id=inst.comp1_id,
        trimestre_id=inst.t3.id,
        seccion_id=inst.sec_id,
        nivel_sugerido="b",
        nivel="b",
        conclusion="Requiere práctica adicional.",
        estado="publicada",
        confirmado_por_id=personal_id,
        confirmado_en=datetime(2026, 11, 15, 10, 0, tzinfo=UTC),
    )
    nivel_act = servicio.actualizar_nivel_optimista(
        docente,
        personal_id=personal_id,
        nivel_id=nivel.id,
        datos=ActualizarNivelTrimestreIn(nivel="A", conclusion="Mejoró notoriamente en evaluación.", version=1),
        ip="181.65.22.14",
    )
    assert nivel_act.version == 2
    assert len(aud.eventos) == 2

    with pytest.raises(ConflictoVersionError):
        servicio.actualizar_nivel_optimista(
            docente,
            personal_id=personal_id,
            nivel_id=nivel.id,
            datos=ActualizarNivelTrimestreIn(nivel="AD", conclusion="", version=1),
            ip="181.65.22.14",
        )


def test_cierre_trimestre_t3_calcula_situacion_final_sin_transversales_y_encola_post_commit():
    servicio, repo, inst, aud, cola, est1, est2 = _escenario_cierre(estado_t3="cierrePreliminar")
    admin = _actor("administrador")
    personal_id = uuid.uuid4()

    # Confirmar niveles de las competencias curriculares C1 y C2 para ambos estudiantes + transversal en C
    for est, n1, n2 in ((est1, "ad", "a"), (est2, "c", "c")):
        repo.guardar_nivel_trimestre(
            estudiante_id=est.estudiante_id,
            competencia_id=inst.comp1_id,
            trimestre_id=inst.t3.id,
            seccion_id=inst.sec_id,
            nivel_sugerido=n1,
            nivel=n1,
            conclusion="Requiere apoyo sostenido en el área." if n1 == "c" else "",
            estado="publicada",
            confirmado_por_id=personal_id,
            confirmado_en=datetime(2026, 12, 15, 10, 0, tzinfo=UTC),
        )
        repo.guardar_nivel_trimestre(
            estudiante_id=est.estudiante_id,
            competencia_id=inst.comp2_id,
            trimestre_id=inst.t3.id,
            seccion_id=inst.sec_id,
            nivel_sugerido=n2,
            nivel=n2,
            conclusion="Requiere apoyo sostenido en el área." if n2 == "c" else "",
            estado="publicada",
            confirmado_por_id=personal_id,
            confirmado_en=datetime(2026, 12, 15, 10, 0, tzinfo=UTC),
        )
        # Competencia transversal en C para est1: NO debe afectar su PRO
        repo.guardar_nivel_trimestre(
            estudiante_id=est.estudiante_id,
            competencia_id=inst.comp_trans_id,
            trimestre_id=inst.t3.id,
            seccion_id=inst.sec_id,
            nivel_sugerido="c",
            nivel="c",
            conclusion="Transversal en inicio.",
            estado="publicada",
            confirmado_por_id=personal_id,
            confirmado_en=datetime(2026, 12, 15, 10, 0, tzinfo=UTC),
        )

    callbacks_post_commit = []
    resultado = servicio.cerrar_trimestre(
        admin,
        trimestre_identificador=3,
        datos=CerrarTrimestreIn(version=1),
        ip="181.65.22.14",
        registrar_post_commit=callbacks_post_commit.append,
    )

    assert resultado.estado == "Cerrado"
    assert resultado.situaciones_calculadas == 2
    assert repo.obtener_situacion_final(est1.estudiante_id, inst.anio_id).codigo == "pro"
    assert repo.obtener_situacion_final(est2.estudiante_id, inst.anio_id).codigo == "per"
    # Post-commit: aún no se encola hasta ejecutar callbacks de commit
    assert len(cola.tareas) == 0
    for cb in callbacks_post_commit:
        cb()
    assert len(cola.tareas) == 1
    assert cola.tareas[0].clave_idempotencia == f"libreta-lote:{inst.t3.id}:{inst.sec_id}"


def test_cierre_trimestre_rechaza_si_hay_niveles_borrador_o_estado_invalido_sin_encolar():
    servicio, repo, inst, _, cola, est1, _ = _escenario_cierre(estado_t3="cierrePreliminar")
    admin = _actor("administrador")
    repo.guardar_nivel_trimestre(
        estudiante_id=est1.estudiante_id,
        competencia_id=inst.comp1_id,
        trimestre_id=inst.t3.id,
        seccion_id=inst.sec_id,
        nivel_sugerido="a",
        nivel="a",
        conclusion="",
        estado="borrador",
        confirmado_por_id=None,
        confirmado_en=None,
    )

    callbacks = []
    with pytest.raises(ValidacionCnebError):
        servicio.cerrar_trimestre(
            admin,
            trimestre_identificador=3,
            datos=CerrarTrimestreIn(version=1),
            ip="181.65.22.14",
            registrar_post_commit=callbacks.append,
        )
    assert callbacks == [] and cola.tareas == []

    serv_en_eval, _, _, _, cola2, _, _ = _escenario_cierre(estado_t3="enEvaluacion")
    with pytest.raises(PeriodoCerradoError):
        serv_en_eval.cerrar_trimestre(
            admin,
            trimestre_identificador=3,
            datos=CerrarTrimestreIn(version=1),
            ip="181.65.22.14",
        )
    assert cola2.tareas == []


def test_decision_manual_situacion_final_valida_sustento_y_audita():
    servicio, repo, inst, aud, _, est1, _ = _escenario_cierre()
    direccion = _actor("direccion")

    with pytest.raises(ValidacionCnebError):
        servicio.registrar_situacion_final_manual(
            direccion,
            estudiante_id=est1.estudiante_id,
            datos=SituacionFinalManualIn(codigo="PRO", sustento="Corto"),
            ip="181.65.22.14",
        )

    guardada = servicio.registrar_situacion_final_manual(
        direccion,
        estudiante_id=est1.estudiante_id,
        datos=SituacionFinalManualIn(
            codigo="RR",
            sustento="Resolución directoral por caso especial de recuperación pedagógica.",
        ),
        ip="181.65.22.14",
    )
    assert guardada.es_manual is True
    assert guardada.codigo == "RR"
    assert len(aud.eventos) == 1
    assert aud.eventos[0]["despues"] == "RR (manual)"
    assert repo.obtener_situacion_final(est1.estudiante_id, inst.anio_id).decididaPorId == direccion.id
