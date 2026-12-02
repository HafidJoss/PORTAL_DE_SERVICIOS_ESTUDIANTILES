# Spec: asistencia · Requirement: Registro diario de asistencia por sección para el Auxiliar (RF19, HU11, AC04, AC07)
# Spec: asistencia · Requirement: Revisión y resolución de justificaciones escritas por el Auxiliar (RF19, RF20, RF18, AC04)  # noqa: E501
# Spec: asistencia · Requirement: Consulta multi-hijo de asistencia mensual y envío de justificaciones escritas del apoderado (RF20, HU16, DA05, RC08)  # noqa: E501
"""Pruebas de integración HTTP (contrato en memoria y PostgreSQL 16 real) del módulo de asistencia."""

import uuid
from datetime import date

import pytest
from sqlalchemy import select

from app.core.ocupacion import ContextoEstudiante
from app.core.pertenencia import obtener_verificador_pertenencia, verificador_desde_mapa
from app.modules.asistencia.dependencies import (
    AuxiliarEnSeccion,
    exigir_auxiliar_de_seccion,
    obtener_servicio_asistencia,
)
from app.modules.asistencia.service import ServicioAsistencia
from app.modules.auditoria.models import EventoAuditoria
from app.modules.institucion.models import AnioLectivo, Seccion
from app.modules.matriculas.models import Matricula
from tests.asistencia.test_unitario_servicio_asistencia import (
    _AuditoriaFalsa,
    _ContextoEscolarFalso,
    _EstudianteActivoFalso,
    _InfoSeccionFalsa,
    _InstitucionFalsa,
    _MatriculasFalsa,
    _RepoAsistenciaFalso,
)
from tests.conftest import crear_app_prueba, crear_cliente, iniciar_sesion
from tests.fabricas import CONTRASENA_PRUEBA, crear_cuenta, vincular_apoderado


def _app_asistencia_en_memoria(
    *, rol: str, seccion_id: uuid.UUID, seccion_autorizada: uuid.UUID, repo, auditoria, est1, est2
):
    app = crear_app_prueba(rol=rol)
    personal_id = uuid.uuid4()
    servicio = ServicioAsistencia(
        repo,
        institucion=_InstitucionFalsa({seccion_id: _InfoSeccionFalsa(seccion_id, "3.° B")}),
        matriculas=_MatriculasFalsa({seccion_id: [est1, est2]}),
        auditoria=auditoria,
        contexto_escolar=_ContextoEscolarFalso(
            {
                est1.estudiante_id: ContextoEstudiante("3.° B", "Julio Gamboa Rojas"),
                est2.estudiante_id: ContextoEstudiante("3.° B", "Julio Gamboa Rojas"),
            }
        ),
        nombre_actor=lambda u: "Héctor Palomino Ayala",
    )
    app.dependency_overrides[obtener_servicio_asistencia] = lambda: servicio

    if rol == "auxiliar":
        def _exigir_aux_prueba(seccion_id: str) -> AuxiliarEnSeccion:
            from app.core.errores import ErrorAplicacion
            from app.modules.identidad.dependencies import obtener_usuario_actual

            actor = app.dependency_overrides[obtener_usuario_actual]()
            if seccion_id != str(seccion_autorizada):
                raise ErrorAplicacion(title="Acceso denegado", detail="Sección no asignada.", status_code=403)
            return AuxiliarEnSeccion(actor=actor, personal_id=personal_id, seccion_id=seccion_autorizada)

        app.dependency_overrides[exigir_auxiliar_de_seccion] = _exigir_aux_prueba
    return app


def test_api_flujo_completo_auxiliar_y_apoderado_con_auditoria_y_bloqueos():
    sec_id = uuid.uuid4()
    otra_sec_id = uuid.uuid4()
    apo_id = str(uuid.uuid4())
    est1 = _EstudianteActivoFalso(uuid.uuid4(), "Luis Ángel Quispe Huamán", "72458193", "05123487210042")
    est2 = _EstudianteActivoFalso(uuid.uuid4(), "Sofía Quispe Huamán", "78120046", "05123487210187")
    repo = _RepoAsistenciaFalso()
    auditoria = _AuditoriaFalsa()

    app_aux = _app_asistencia_en_memoria(
        rol="auxiliar",
        seccion_id=sec_id,
        seccion_autorizada=sec_id,
        repo=repo,
        auditoria=auditoria,
        est1=est1,
        est2=est2,
    )
    cli_aux = crear_cliente(app_aux)

    # 1. Consulta diaria inicial vacía y registro masivo idempotente
    consulta = cli_aux.get(f"/api/v1/asistencia/secciones/{sec_id}/diaria", params={"fecha": "2026-11-10"})
    assert consulta.status_code == 200
    assert consulta.json()["total_estudiantes"] == 2
    assert consulta.json()["registrados"] == 0

    reg_ok = cli_aux.put(
        f"/api/v1/asistencia/secciones/{sec_id}/diaria",
        json={
            "fecha": "2026-11-10",
            "registros": [
                {"estudiante_id": str(est1.estudiante_id), "codigo": "F", "observacion": "No asistió"},
                {"estudiante_id": str(est2.estudiante_id), "codigo": "P"},
            ],
        },
    )
    assert reg_ok.status_code == 200
    assert reg_ok.json()["registrados"] == 2

    # 2. Rechazos 403 (sección no asignada) y 422 (código inválido o estudiante ajeno)
    assert (
        cli_aux.get(f"/api/v1/asistencia/secciones/{otra_sec_id}/diaria", params={"fecha": "2026-11-10"}).status_code
        == 403
    )
    assert (
        cli_aux.put(
            f"/api/v1/asistencia/secciones/{sec_id}/diaria",
            json={"fecha": "2026-11-10", "registros": [{"estudiante_id": str(est1.estudiante_id), "codigo": "XX"}]},
        ).status_code
        == 422
    )
    assert (
        cli_aux.put(
            f"/api/v1/asistencia/secciones/{sec_id}/diaria",
            json={"fecha": "2026-11-10", "registros": [{"estudiante_id": str(uuid.uuid4()), "codigo": "P"}]},
        ).status_code
        == 422
    )

    # 3. Apoderado consulta mes y envía justificación; bloqueado en hijo ajeno (DA05)
    app_apo = _app_asistencia_en_memoria(
        rol="apoderado",
        seccion_id=sec_id,
        seccion_autorizada=sec_id,
        repo=repo,
        auditoria=auditoria,
        est1=est1,
        est2=est2,
    )
    app_apo.dependency_overrides[obtener_verificador_pertenencia] = lambda: verificador_desde_mapa(
        {apo_id: {str(est1.estudiante_id)}}
    )
    cli_apo = crear_cliente(app_apo)

    mes_est1 = cli_apo.get(
        f"/api/v1/asistencia/estudiantes/{est1.estudiante_id}?mes=11&anio=2026&apoderado_id={apo_id}"
    )
    assert mes_est1.status_code == 200
    inc_id = mes_est1.json()["incidencias"][0]["id"]
    assert (
        cli_apo.get(
            f"/api/v1/asistencia/estudiantes/{est2.estudiante_id}?mes=11&anio=2026&apoderado_id={apo_id}"
        ).status_code
        == 403
    )

    enviada = cli_apo.post(
        f"/api/v1/asistencia/apoderados/{apo_id}/hijos/{est1.estudiante_id}/justificaciones",
        json={"incidencia_id": inc_id, "motivo": "Cita médica", "detalle": "Constancia de atención ambulatoria."},
    )
    assert enviada.status_code == 201
    just_id = enviada.json()["id"]

    # 4. Auxiliar lista y aprueba la justificación (F -> FJ + auditoría), y doble resolución da 409
    lista = cli_aux.get(f"/api/v1/asistencia/secciones/{sec_id}/justificaciones")
    assert lista.status_code == 200 and lista.json()["pendientes"] == 1

    aprobada = cli_aux.post(
        f"/api/v1/asistencia/secciones/{sec_id}/justificaciones/{just_id}/resolver",
        json={"accion": "aprobar", "respuesta": "Constancia médica recibida."},
        headers={"X-Forwarded-For": "181.65.22.14"},
    )
    assert aprobada.status_code == 200
    assert aprobada.json()["estado"] == "aprobada"
    assert aprobada.json()["codigo_asistencia"] == "FJ"
    assert len(auditoria.eventos) == 1

    doble = cli_aux.post(
        f"/api/v1/asistencia/secciones/{sec_id}/justificaciones/{just_id}/resolver",
        json={"accion": "rechazar", "respuesta": "Intento de doble resolución."},
    )
    assert doble.status_code == 409


@pytest.mark.parametrize("rol_no_auxiliar", ["docente", "estudiante", "apoderado", "administrador"])
def test_api_endpoints_auxiliar_rechazan_403_a_otros_roles(rol_no_auxiliar: str):
    sec_id = uuid.uuid4()
    app = crear_app_prueba(rol=rol_no_auxiliar)
    cli = crear_cliente(app)

    assert cli.get(f"/api/v1/asistencia/secciones/{sec_id}/diaria", params={"fecha": "2026-11-10"}).status_code == 403
    assert (
        cli.put(
            f"/api/v1/asistencia/secciones/{sec_id}/diaria",
            json={"fecha": "2026-11-10", "registros": [{"estudiante_id": str(uuid.uuid4()), "codigo": "P"}]},
        ).status_code
        == 403
    )


@pytest.mark.integracion
def test_bd_auxiliar_registra_asistencia_resuelve_justificacion_y_audita(app_bd, sesion_bd):
    aux = crear_cuenta(sesion_bd, rol="auxiliar", documento="20045671", nombres="Héctor", apellidos="Palomino Ayala")
    crear_cuenta(sesion_bd, rol="auxiliar", documento="20045672", nombres="Raúl", apellidos="Quispe")
    apo = crear_cuenta(sesion_bd, rol="apoderado", documento="40871256", nombres="Rosa", apellidos="Huamán Ccori")
    est = crear_cuenta(
        sesion_bd,
        rol="estudiante",
        documento="72458193",
        nombres="Luis Ángel",
        apellidos="Quispe Huamán",
        codigo_siagie="05123487210042",
    )
    vincular_apoderado(sesion_bd, apo, est)

    anio = AnioLectivo(anio=2026, fechaInicio=date(2026, 3, 2), fechaFin=date(2026, 12, 18), vigente=True)
    sesion_bd.add(anio)
    sesion_bd.flush()
    seccion = Seccion(anioLectivoId=anio.id, nivel="secundaria", grado=3, letra="B", auxiliarId=aux.personal.id)
    sesion_bd.add(seccion)
    sesion_bd.flush()
    sesion_bd.add(
        Matricula(
            estudianteId=est.estudiante.id, anioLectivoId=anio.id, seccionId=seccion.id, nivel="secundaria", grado=3
        )
    )
    sesion_bd.flush()

    cli_aux = crear_cliente(app_bd)
    assert iniciar_sesion(cli_aux, "20045671", CONTRASENA_PRUEBA).status_code == 200
    cli_otro = crear_cliente(app_bd)
    assert iniciar_sesion(cli_otro, "20045672", CONTRASENA_PRUEBA).status_code == 200
    cli_apo = crear_cliente(app_bd)
    assert iniciar_sesion(cli_apo, "40871256", CONTRASENA_PRUEBA).status_code == 200

    assert (
        cli_otro.get(f"/api/v1/asistencia/secciones/{seccion.id}/diaria", params={"fecha": "2026-11-10"}).status_code
        == 403
    )

    reg = cli_aux.put(
        f"/api/v1/asistencia/secciones/{seccion.id}/diaria",
        json={"fecha": "2026-11-10", "registros": [{"estudiante_id": str(est.estudiante.id), "codigo": "F"}]},
    )
    assert reg.status_code == 200

    mes = cli_apo.get(
        f"/api/v1/asistencia/estudiantes/{est.estudiante.id}?mes=11&anio=2026&apoderado_id={apo.persona.id}"
    )
    inc_id = mes.json()["incidencias"][0]["id"]
    just = cli_apo.post(
        f"/api/v1/asistencia/apoderados/{apo.persona.id}/hijos/{est.estudiante.id}/justificaciones",
        json={"incidencia_id": inc_id, "motivo": "Salud", "detalle": "Constancia médica presentada."},
    )
    assert just.status_code == 201
    just_id = just.json()["id"]

    res = cli_aux.post(
        f"/api/v1/asistencia/secciones/{seccion.id}/justificaciones/{just_id}/resolver",
        json={"accion": "aprobar", "respuesta": "Constancia validada."},
        headers={"X-Forwarded-For": "181.65.22.14"},
    )
    assert res.status_code == 200 and res.json()["codigo_asistencia"] == "FJ"

    eventos = list(sesion_bd.scalars(select(EventoAuditoria).where(EventoAuditoria.entidadId == uuid.UUID(just_id))))
    assert len(eventos) == 1
    assert eventos[0].valorAnterior == {"texto": "F (en_revision)"}
    assert eventos[0].valorNuevo == {"texto": "FJ (aprobada)"}
    assert str(eventos[0].ipOrigen) == "181.65.22.14"
