# Spec: plataforma-web · Requirement: Endpoint de verificación de salud y contratos OpenAPI (RC03, AC06)
# Spec: evaluacion · Requirement: Registro de sesiones de clase, criterios y Nota del día
# Spec: evaluacion · Requirement: Gestión de actividades, cierre RF22 y observaciones RF24
"""Pruebas de contrato HTTP de evaluación sobre ServicioEvaluacion real con repositorio en memoria."""

import uuid
from datetime import UTC, date, datetime

from app.core.database import obtener_sesion_bd
from app.core.pertenencia import obtener_verificador_pertenencia, verificador_desde_mapa
from app.main import crear_app
from app.modules.evaluacion.dependencies import (
    DocenteEnSeccion,
    exigir_docente_de_seccion,
    obtener_personal_docente,
    obtener_servicio_evaluacion,
)
from app.modules.evaluacion.service import ServicioEvaluacion
from app.modules.identidad.dependencies import obtener_usuario_actual
from app.modules.matriculas.service import EstudianteActivoSeccion
from tests.conftest import crear_app_prueba, crear_cliente
from tests.evaluacion.test_unitario_servicio_seguimiento import (
    AuditoriaEvaluacionFalsa,
    InstitucionEvaluacionFalsa,
    MatriculasEvaluacionFalsa,
    RepoEvaluacionFalso,
)

EST_1 = uuid.UUID("00000000-0000-4000-8000-000000000101")
EST_2 = uuid.UUID("00000000-0000-4000-8000-000000000102")
EST_AJENO = uuid.UUID("00000000-0000-4000-8000-000000000199")
APO_1 = str(uuid.UUID("00000000-0000-4000-8000-000000000110"))
DOC_PERSONAL = uuid.UUID("00000000-0000-4000-8000-000000000201")


def _app_contrato(rol: str):
    repo = RepoEvaluacionFalso()
    inst = InstitucionEvaluacionFalsa(estado_t3="enEvaluacion")
    est1 = EstudianteActivoSeccion(EST_1, "Luis Ángel Quispe Huamán", "72458193", "05123487210042")
    est2 = EstudianteActivoSeccion(EST_2, "Sofía Quispe Huamán", "78120046", "05123487210187")
    ahora = datetime(2026, 11, 12, 10, 0, tzinfo=UTC)

    act_trab = repo.crear_actividad(
        seccionId=inst.sec_id,
        asignaturaId=inst.asig_id,
        trimestreId=inst.t3.id,
        docenteId=DOC_PERSONAL,
        competenciaId=inst.comp1_id,
        tipo="trabajo",
        titulo="Ficha: funciones lineales",
        descripcion="Resolver ejercicios 1 al 12.",
        fechaActividad=date(2026, 11, 11),
        fechaEntrega=date(2026, 11, 18),
        estado="publicada",
        publicadaEn=ahora,
    )
    act_ses = repo.crear_actividad(
        seccionId=inst.sec_id,
        asignaturaId=inst.asig_id,
        trimestreId=inst.t3.id,
        docenteId=DOC_PERSONAL,
        competenciaId=inst.comp1_id,
        tipo="sesionClase",
        titulo="Sesión 16: método de igualación",
        descripcion="Ficha de aula",
        fechaActividad=date(2026, 11, 12),
        estado="borrador",
    )
    repo.crear_criterios_sesion(act_ses.id, [("K1", None), ("K2", None), ("K3", None), ("K4", None)])
    act_ses_pub = repo.crear_actividad(
        seccionId=inst.sec_id,
        asignaturaId=inst.asig_id,
        trimestreId=inst.t3.id,
        docenteId=DOC_PERSONAL,
        competenciaId=inst.comp1_id,
        tipo="sesionClase",
        titulo="Sesión 15: ecuaciones",
        descripcion="",
        fechaActividad=date(2026, 11, 10),
        estado="publicada",
        publicadaEn=ahora,
    )
    repo.guardar_resultado_actividad(
        actividad_id=act_trab.id, estudiante_id=EST_1, estado="pendiente", nivel=None, comentario="", calificado_en=None
    )
    repo.guardar_resultado_actividad(
        actividad_id=act_ses_pub.id,
        estudiante_id=EST_1,
        estado="calificado",
        nivel="a",
        comentario="Buena participación.",
        calificado_en=ahora,
    )
    repo.guardar_nivel_trimestre(
        estudiante_id=EST_1,
        competencia_id=inst.comp1_id,
        trimestre_id=inst.t1.id,
        seccion_id=inst.sec_id,
        nivel_sugerido="a",
        nivel="a",
        conclusion="Buen desempeño.",
        estado="publicada",
        confirmado_por_id=DOC_PERSONAL,
        confirmado_en=ahora,
    )
    msg = repo.crear_mensaje(
        seccionId=inst.sec_id,
        autorId=uuid.uuid4(),
        estudianteId=EST_1,
        tipo="tarea",
        asunto="Práctica semanal",
        cuerpo="Revisar ejercicios.",
        estado="publicada",
        publicadoEn=ahora,
    )

    servicio = ServicioEvaluacion(
        repo,
        institucion=inst,
        matriculas=MatriculasEvaluacionFalsa(inst.sec_id, [est1, est2]),
        auditoria=AuditoriaEvaluacionFalsa(),
        nombre_actor=lambda u: "Prof. Julio Gamboa Rojas",
    )

    app = crear_app_prueba(rol=rol)
    app.dependency_overrides[obtener_servicio_evaluacion] = lambda: servicio
    app.dependency_overrides[obtener_verificador_pertenencia] = lambda: verificador_desde_mapa(
        {APO_1: {str(EST_1), str(EST_2)}}
    )
    if rol == "docente":
        app.dependency_overrides[exigir_docente_de_seccion] = lambda seccion_id: DocenteEnSeccion(
            actor=app.dependency_overrides[obtener_usuario_actual](),
            personal_id=DOC_PERSONAL,
            seccion_id=inst.sec_id,
        )
        app.dependency_overrides[obtener_personal_docente] = lambda: (
            app.dependency_overrides[obtener_usuario_actual](),
            DOC_PERSONAL,
        )
    return app, inst.sec_id, act_ses.id, msg.id


def test_evaluacion_calificaciones_responde_niveles_y_conclusiones():
    app, _, _, _ = _app_contrato(rol="estudiante")
    client = crear_cliente(app)

    resp = client.get(f"/api/v1/evaluacion/estudiantes/{EST_1}/calificaciones")

    assert resp.status_code == 200
    body = resp.json()
    assert len(body["cursos"]) >= 1
    assert body["criterio_sugerencia"] == "mediana_capacidades"


def test_evaluacion_actividades_diferencia_trabajo_y_sesion_clase():
    app, _, _, _ = _app_contrato(rol="estudiante")
    client = crear_cliente(app)

    resp = client.get(f"/api/v1/evaluacion/estudiantes/{EST_1}/actividades")

    assert resp.status_code == 200
    tipos = {a["tipo"] for a in resp.json()["actividades"]}
    assert "trabajo" in tipos
    assert "sesion_clase" in tipos


def test_evaluacion_mensajes_lectura_y_respuesta_en_hilo():
    app, _, _, msg_id = _app_contrato(rol="estudiante")
    client = crear_cliente(app)

    lista = client.get(f"/api/v1/evaluacion/estudiantes/{EST_1}/mensajes")
    assert lista.status_code == 200
    assert lista.json()["mensajes"][0]["id"] == str(msg_id)

    leer = client.post(f"/api/v1/evaluacion/mensajes/{msg_id}/leer")
    assert leer.status_code == 200 and leer.json()["lectura_confirmada"] is True

    resp = client.post(
        f"/api/v1/evaluacion/mensajes/{msg_id}/respuestas",
        json={"contenido": "Profesor, revisé la ficha y tengo una consulta sobre el punto 3."},
    )
    assert resp.status_code == 200 and resp.json()["mensaje_id"] == str(msg_id)
    assert client.post(f"/api/v1/evaluacion/mensajes/{msg_id}/respuestas", json={"contenido": ""}).status_code == 422


def test_evaluacion_docente_panel_sesiones_cierre_y_observaciones():
    app, sec_id, ses_id, _ = _app_contrato(rol="docente")
    client = crear_cliente(app)

    panel = client.get(f"/api/v1/evaluacion/docentes/{DOC_PERSONAL}/secciones/{sec_id}/clases")
    assert panel.status_code == 200
    assert len(panel.json()["estudiantes"]) == 2

    incompleta = client.put(
        f"/api/v1/evaluacion/docentes/{DOC_PERSONAL}/secciones/{sec_id}/sesiones/{ses_id}/notas",
        json={"notas_por_estudiante": {"0": ["A", "A", "AD", "A"]}, "publicar": True},
    )
    assert incompleta.status_code == 422

    ok = client.put(
        f"/api/v1/evaluacion/docentes/{DOC_PERSONAL}/secciones/{sec_id}/sesiones/{ses_id}/notas",
        json={"notas_por_estudiante": {"0": ["A", "A", "B", "A"], "1": ["AD", "A", "A", "A"]}, "publicar": True},
    )
    assert ok.status_code == 200 and ok.json()["estado"] == "registrada"

    cierre_invalido = client.post(
        f"/api/v1/evaluacion/docentes/{DOC_PERSONAL}/secciones/{sec_id}/cierre/confirmar",
        json={
            "competencia": "C1",
            "nivel_educativo": "Secundaria",
            "filas": [{"estudiante_idx": 0, "nivel": "C", "conclusion": "Falta"}],
        },
    )
    assert cierre_invalido.status_code == 422

    cierre_ok = client.post(
        f"/api/v1/evaluacion/docentes/{DOC_PERSONAL}/secciones/{sec_id}/cierre/confirmar",
        json={
            "competencia": "C1",
            "nivel_educativo": "Secundaria",
            "filas": [
                {
                    "estudiante_idx": 0,
                    "nivel": "C",
                    "conclusion": "Requiere reforzar resolución de problemas de cantidad.",
                },
                {"estudiante_idx": 1, "nivel": "A", "conclusion": ""},
            ],
        },
    )
    assert cierre_ok.status_code == 200 and cierre_ok.json()["confirmada"] is True


def test_evaluacion_rechaza_401_sin_sesion_y_403_por_rol():
    app = crear_app()
    app.dependency_overrides[obtener_sesion_bd] = lambda: None
    sin_sesion = crear_cliente(app)
    assert sin_sesion.get(f"/api/v1/evaluacion/estudiantes/{EST_1}/calificaciones").status_code == 401
    assert sin_sesion.post("/api/v1/evaluacion/trimestres/3/cerrar").status_code == 401

    app_est, sec_id, _, _ = _app_contrato(rol="estudiante")
    cli_est = crear_cliente(app_est)
    assert cli_est.get(f"/api/v1/evaluacion/docentes/{DOC_PERSONAL}/secciones/{sec_id}/clases").status_code == 403
    assert cli_est.post("/api/v1/evaluacion/trimestres/3/cerrar").status_code == 403
