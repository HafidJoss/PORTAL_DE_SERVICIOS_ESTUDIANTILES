# Spec: evaluacion · Requirement: Pertenencia docente por sección y persistencia de hilos de mensajes (RF04, RF24, RF25, DA05)  # noqa: E501
# Spec: evaluacion · Requirement: Registro de sesiones de clase, criterios y Nota del día
"""Pruebas de integración HTTP de seguimiento diario, pertenencia docente e hilos."""

import uuid

from app.core.errores import ErrorAplicacion
from app.core.pertenencia import obtener_verificador_pertenencia, verificador_desde_mapa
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


def _app_seguimiento(*, rol: str, repo, inst, aud, est1, est2, personal_id: uuid.UUID, apo_id: str | None = None):
    app = crear_app_prueba(rol=rol)
    servicio = ServicioEvaluacion(
        repo,
        institucion=inst,
        matriculas=MatriculasEvaluacionFalsa(inst.sec_id, [est1, est2]),
        auditoria=aud,
        nombre_actor=lambda u: "Prof. Julio Gamboa Rojas",
    )
    app.dependency_overrides[obtener_servicio_evaluacion] = lambda: servicio

    if rol == "docente":
        def _exigir_doc_sec(seccion_id: str) -> DocenteEnSeccion:
            actor = app.dependency_overrides[obtener_usuario_actual]()
            if seccion_id != str(inst.sec_id):
                raise ErrorAplicacion(title="Acceso denegado", detail="Sección no asignada.", status_code=403)
            return DocenteEnSeccion(actor=actor, personal_id=personal_id, seccion_id=inst.sec_id)

        app.dependency_overrides[exigir_docente_de_seccion] = _exigir_doc_sec
        app.dependency_overrides[obtener_personal_docente] = lambda: (
            app.dependency_overrides[obtener_usuario_actual](),
            personal_id,
        )
    if apo_id is not None:
        app.dependency_overrides[obtener_verificador_pertenencia] = lambda: verificador_desde_mapa(
            {apo_id: {str(est1.estudiante_id)}}
        )
    return app


def test_api_docente_pertenencia_seccion_sesiones_actividades_observaciones_e_hilos():
    repo = RepoEvaluacionFalso()
    inst = InstitucionEvaluacionFalsa(estado_t3="enEvaluacion")
    aud = AuditoriaEvaluacionFalsa()
    personal_id = uuid.uuid4()
    est1 = EstudianteActivoSeccion(uuid.uuid4(), "Luis Ángel Quispe Huamán", "72458193", "05123487210042")
    est2 = EstudianteActivoSeccion(uuid.uuid4(), "Sofía Quispe Huamán", "78120046", "05123487210187")
    apo_id = str(uuid.uuid4())

    cli_doc = crear_cliente(
        _app_seguimiento(rol="docente", repo=repo, inst=inst, aud=aud, est1=est1, est2=est2, personal_id=personal_id)
    )

    # 1. Sección ajena rechazada con 403
    otra_sec = uuid.uuid4()
    assert cli_doc.get(f"/api/v1/evaluacion/docentes/{personal_id}/secciones/{otra_sec}/clases").status_code == 403

    # 2. Panel y sesión K1..K4
    panel = cli_doc.get(f"/api/v1/evaluacion/docentes/{personal_id}/secciones/{inst.sec_id}/clases")
    assert panel.status_code == 200
    assert len(panel.json()["estudiantes"]) == 2

    creada = cli_doc.post(
        f"/api/v1/evaluacion/docentes/{personal_id}/secciones/{inst.sec_id}/sesiones",
        json={
            "competencia": "C1",
            "capacidad_idx": 0,
            "tema": "Sistemas de ecuaciones",
            "evidencia": "Práctica guiada",
            "fecha": "2026-11-12",
            "criterios": ["K1", "K2", "K3", "K4"],
        },
    )
    assert creada.status_code == 201
    ses_id = creada.json()["id"]

    pub = cli_doc.put(
        f"/api/v1/evaluacion/docentes/{personal_id}/secciones/{inst.sec_id}/sesiones/{ses_id}/notas",
        json={"notas_por_estudiante": {"0": ["A", "A", "AD", "A"], "1": ["B", "B", "A", "B"]}, "publicar": True},
    )
    assert pub.status_code == 200 and pub.json()["estado"] == "registrada"

    # 3. Actividad, observación y mensaje docente
    act = cli_doc.post(
        f"/api/v1/evaluacion/docentes/{personal_id}/secciones/{inst.sec_id}/actividades",
        json={"titulo": "Ficha integradora", "fecha_entrega": "2026-11-24", "competencia": "C2", "estado": "borrador"},
    )
    assert act.status_code == 201
    assert (
        cli_doc.post(f"/api/v1/evaluacion/docentes/{personal_id}/actividades/{act.json()['id']}/publicar").status_code
        == 200
    )

    obs = cli_doc.post(
        f"/api/v1/evaluacion/docentes/{personal_id}/secciones/{inst.sec_id}/observaciones",
        json={"estudiante_idx": 0, "tipo": "Positiva", "texto": "Excelente participación en clase."},
    )
    assert obs.status_code == 201

    msg = cli_doc.post(
        f"/api/v1/evaluacion/docentes/{personal_id}/mensajes",
        json={
            "tipo": "Tarea",
            "seccion_id": str(inst.sec_id),
            "estudiante_idx": 0,
            "asunto": "Repasar ficha",
            "cuerpo": "Revisar los ejercicios propuestos antes del examen.",
        },
    )
    assert msg.status_code == 201
    msg_id = msg.json()["id"]

    # 4. Apoderado consulta mensajes (DA05 403 en ajeno), confirma lectura y responde
    cli_apo = crear_cliente(
        _app_seguimiento(
            rol="apoderado", repo=repo, inst=inst, aud=aud, est1=est1, est2=est2, personal_id=personal_id, apo_id=apo_id
        )
    )
    assert (
        cli_apo.get(f"/api/v1/evaluacion/estudiantes/{est2.estudiante_id}/mensajes?apoderado_id={apo_id}").status_code
        == 403
    )
    bandeja = cli_apo.get(f"/api/v1/evaluacion/estudiantes/{est1.estudiante_id}/mensajes?apoderado_id={apo_id}")
    assert bandeja.status_code == 200 and bandeja.json()["sin_leer"] == 1

    assert cli_apo.post(f"/api/v1/evaluacion/mensajes/{msg_id}/leer").status_code == 200
    assert (
        cli_apo.post(
            f"/api/v1/evaluacion/mensajes/{msg_id}/respuestas", json={"contenido": "Gracias profesor."}
        ).status_code
        == 200
    )
