# Spec: plataforma-web · Requirement: Endpoint de verificación de salud y contratos OpenAPI (RC03, AC06)
# Spec: asistencia · Requirement: Consulta multi-hijo de asistencia mensual y envío de justificaciones escritas del apoderado (RF20, HU16, DA05, RC08)  # noqa: E501
import uuid
from datetime import date

from app.core.database import obtener_sesion_bd
from app.core.ocupacion import ContextoEstudiante
from app.core.pertenencia import obtener_verificador_pertenencia, verificador_desde_mapa
from app.main import crear_app
from app.modules.asistencia.dependencies import obtener_servicio_asistencia
from app.modules.asistencia.service import ServicioAsistencia
from tests.asistencia.test_unitario_servicio_asistencia import (
    _AuditoriaFalsa,
    _ContextoEscolarFalso,
    _EstudianteActivoFalso,
    _InfoSeccionFalsa,
    _InstitucionFalsa,
    _MatriculasFalsa,
    _RepoAsistenciaFalso,
)
from tests.conftest import crear_app_prueba, crear_cliente

EST_1 = uuid.UUID("00000000-0000-4000-8000-000000000001")
EST_2 = uuid.UUID("00000000-0000-4000-8000-000000000002")
EST_AJENO = uuid.UUID("00000000-0000-4000-8000-000000000099")
APO_1 = str(uuid.UUID("00000000-0000-4000-8000-000000000010"))


def _app_contrato_asistencia(rol: str):
    sec_3b = uuid.uuid4()
    sec_1a = uuid.uuid4()
    aux_id = uuid.uuid4()
    repo = _RepoAsistenciaFalso()
    repo.guardar_registro_diario(
        estudiante_id=EST_1,
        seccion_id=sec_3b,
        fecha=date(2026, 11, 2),
        codigo="p",
        registrado_por_id=aux_id,
        observacion=None,
    )
    reg_t1 = repo.guardar_registro_diario(
        estudiante_id=EST_1,
        seccion_id=sec_3b,
        fecha=date(2026, 11, 4),
        codigo="t",
        registrado_por_id=aux_id,
        observacion="Ingreso 08:09.",
    )
    reg_fj1 = repo.guardar_registro_diario(
        estudiante_id=EST_1,
        seccion_id=sec_3b,
        fecha=date(2026, 11, 6),
        codigo="fj",
        registrado_por_id=aux_id,
        observacion="Cita médica justificada por el apoderado.",
    )
    reg_sof_t1 = repo.guardar_registro_diario(
        estudiante_id=EST_2,
        seccion_id=sec_1a,
        fecha=date(2026, 11, 10),
        codigo="t",
        registrado_por_id=aux_id,
        observacion="Ingreso 07:54 a primera hora.",
    )

    servicio = ServicioAsistencia(
        repo,
        institucion=_InstitucionFalsa(
            {sec_3b: _InfoSeccionFalsa(sec_3b, "3.° B"), sec_1a: _InfoSeccionFalsa(sec_1a, "1.° A")}
        ),
        matriculas=_MatriculasFalsa(
            {
                sec_3b: [_EstudianteActivoFalso(EST_1, "Luis Ángel Quispe Huamán", "72458193", "05123487210042")],
                sec_1a: [_EstudianteActivoFalso(EST_2, "Sofía Quispe Huamán", "78120046", "05123487210187")],
            }
        ),
        auditoria=_AuditoriaFalsa(),
        contexto_escolar=_ContextoEscolarFalso(
            {
                EST_1: ContextoEstudiante("3.° B", "Julio Gamboa Rojas"),
                EST_2: ContextoEstudiante("1.° A", "Julio Gamboa Rojas"),
            }
        ),
    )

    app = crear_app_prueba(rol=rol)
    app.dependency_overrides[obtener_servicio_asistencia] = lambda: servicio
    app.dependency_overrides[obtener_verificador_pertenencia] = lambda: verificador_desde_mapa(
        {APO_1: {str(EST_1), str(EST_2)}}
    )
    return app, reg_t1.id, reg_fj1.id, reg_sof_t1.id


def test_asistencia_mensual_responde_kpis_calendario_e_incidencias():
    app, _, _, _ = _app_contrato_asistencia(rol="estudiante")
    client = crear_cliente(app)

    resp = client.get(f"/api/v1/asistencia/estudiantes/{EST_1}?mes=11&anio=2026")

    assert resp.status_code == 200
    body = resp.json()
    assert body["mes"] == 11
    assert "kpis" in body
    assert len(body["dias"]) >= 1
    assert "incidencias" in body


def test_asistencia_apoderado_multi_hijo_y_justificaciones():
    app, inc_t1_id, inc_fj1_id, inc_sof_t1_id = _app_contrato_asistencia(rol="apoderado")
    client = crear_cliente(app)

    hijo_1 = client.get(f"/api/v1/asistencia/estudiantes/{EST_1}?mes=11&anio=2026&apoderado_id={APO_1}")
    assert hijo_1.status_code == 200
    assert hijo_1.json()["seccion"] == "3.° B"
    inc_t1 = next(i for i in hijo_1.json()["incidencias"] if i["id"] == str(inc_t1_id))
    assert inc_t1["puede_justificar"] is True

    hijo_2 = client.get(f"/api/v1/asistencia/estudiantes/{EST_2}?mes=11&anio=2026&apoderado_id={APO_1}")
    assert hijo_2.status_code == 200
    assert hijo_2.json()["seccion"] == "1.° A"
    assert any(i["id"] == str(inc_sof_t1_id) and i["puede_justificar"] for i in hijo_2.json()["incidencias"])

    ajeno_get = client.get(f"/api/v1/asistencia/estudiantes/{EST_AJENO}?mes=11&anio=2026&apoderado_id={APO_1}")
    assert ajeno_get.status_code == 403
    assert ajeno_get.json()["status"] == 403

    just_ok = client.post(
        f"/api/v1/asistencia/apoderados/{APO_1}/hijos/{EST_1}/justificaciones",
        json={
            "incidencia_id": str(inc_t1_id),
            "motivo": "Salud / Cita médica",
            "detalle": "Tuvo control médico temprano y presentó constancia.",
        },
    )
    assert just_ok.status_code == 201
    assert just_ok.json()["estado"] == "en_revision"
    assert just_ok.json()["incidencia_id"] == str(inc_t1_id)

    just_corta = client.post(
        f"/api/v1/asistencia/apoderados/{APO_1}/hijos/{EST_1}/justificaciones",
        json={"incidencia_id": str(inc_t1_id), "motivo": "Transporte", "detalle": "Mal"},
    )
    assert just_corta.status_code == 422
    assert just_corta.json()["status"] == 422

    just_no_existe = client.post(
        f"/api/v1/asistencia/apoderados/{APO_1}/hijos/{EST_1}/justificaciones",
        json={
            "incidencia_id": str(uuid.uuid4()),
            "motivo": "Transporte",
            "detalle": "Hubo congestión vehicular en la ruta.",
        },
    )
    assert just_no_existe.status_code == 404

    just_ya_hecha = client.post(
        f"/api/v1/asistencia/apoderados/{APO_1}/hijos/{EST_1}/justificaciones",
        json={
            "incidencia_id": str(inc_fj1_id),
            "motivo": "Salud / Cita médica",
            "detalle": "Incidencia ya justificada previamente.",
        },
    )
    assert just_ya_hecha.status_code == 400

    ajeno_post = client.post(
        f"/api/v1/asistencia/apoderados/{APO_1}/hijos/{EST_AJENO}/justificaciones",
        json={
            "incidencia_id": str(inc_t1_id),
            "motivo": "Motivo familiar",
            "detalle": "Asunto familiar urgente debidamente comunicado.",
        },
    )
    assert ajeno_post.status_code == 403
    assert ajeno_post.json()["status"] == 403


def _crear_cliente_sin_sesion():
    app = crear_app()
    app.dependency_overrides[obtener_sesion_bd] = lambda: None
    return crear_cliente(app)


def test_asistencia_rechaza_401_sin_cookie_de_sesion():
    client = _crear_cliente_sin_sesion()

    resp_get = client.get(f"/api/v1/asistencia/estudiantes/{EST_1}?mes=11&anio=2026")
    assert resp_get.status_code == 401

    resp_post = client.post(
        f"/api/v1/asistencia/apoderados/{APO_1}/hijos/{EST_1}/justificaciones",
        json={
            "incidencia_id": str(uuid.uuid4()),
            "motivo": "Salud / Cita médica",
            "detalle": "Tuvo control médico temprano y presentó constancia.",
        },
    )
    assert resp_post.status_code == 401


def test_asistencia_rechaza_403_con_rol_incorrecto():
    app, inc_t1_id, _, _ = _app_contrato_asistencia(rol="docente")
    client = crear_cliente(app)

    assert client.get(f"/api/v1/asistencia/estudiantes/{EST_1}?mes=11&anio=2026").status_code == 403
    assert (
        client.post(
            f"/api/v1/asistencia/apoderados/{APO_1}/hijos/{EST_1}/justificaciones",
            json={
                "incidencia_id": str(inc_t1_id),
                "motivo": "Salud / Cita médica",
                "detalle": "Tuvo control médico temprano y presentó constancia.",
            },
        ).status_code
        == 403
    )
