# Spec: plataforma-web · Requirement: Endpoint de verificación de salud y contratos OpenAPI (RC03, AC06)
# Spec: seguimiento · Requirement: Composición real de seguimiento multi-hijo, cursor en novedades y última visita (RF01, RF26, DA05, ADR-006)  # noqa: E501
# Spec: seguimiento · Requirement: Avance de calificaciones, asistencia y pendientes por sección (RF31, HU17, AC04)
"""Pruebas de integración HTTP de seguimiento compuesto (multi-hijo real, cursor, ultimaVisita y RF31)."""

import uuid

from app.core.database import obtener_sesion_bd
from app.core.pertenencia import obtener_verificador_pertenencia, verificador_desde_mapa
from app.main import crear_app
from app.modules.identidad.dependencies import obtener_usuario_actual
from app.modules.seguimiento.dependencies import (
    obtener_actor_y_personal_opcional,
    obtener_personal_docente_seguimiento,
    obtener_servicio_seguimiento,
)
from tests.conftest import crear_app_prueba, crear_cliente
from tests.seguimiento.test_unitario_servicio_seguimiento import _armar


def _app_seg(rol: str, servicio, *, personal_id=None, apo_id: str | None = None, hijos: set[str] | None = None):
    app = crear_app_prueba(rol=rol)
    app.dependency_overrides[obtener_servicio_seguimiento] = lambda: servicio
    app.dependency_overrides[obtener_actor_y_personal_opcional] = lambda: (
        app.dependency_overrides[obtener_usuario_actual](),
        personal_id,
    )
    if rol == "docente" and personal_id is not None:
        app.dependency_overrides[obtener_personal_docente_seguimiento] = lambda: (
            app.dependency_overrides[obtener_usuario_actual](),
            personal_id,
        )
    if apo_id is not None and hijos is not None:
        app.dependency_overrides[obtener_verificador_pertenencia] = lambda: verificador_desde_mapa({apo_id: hijos})
    return app


def test_seguimiento_estudiante_inicio_cursor_visto_y_cursos():
    servicio, _, inst, _, est1_id, _ = _armar()
    cli = crear_cliente(_app_seg("estudiante", servicio))

    p1 = cli.get(f"/api/v1/seguimiento/estudiantes/{est1_id}/inicio", params={"limite": 2})
    assert p1.status_code == 200
    body1 = p1.json()
    assert len(body1["novedades"]) == 2
    assert body1["siguiente_cursor"] is not None

    p2 = cli.get(
        f"/api/v1/seguimiento/estudiantes/{est1_id}/inicio",
        params={"limite": 2, "cursor": body1["siguiente_cursor"]},
    )
    assert p2.status_code == 200
    assert {n["id"] for n in body1["novedades"]}.isdisjoint({n["id"] for n in p2.json()["novedades"]})

    # Cursor corrupto -> 422
    assert (
        cli.get(f"/api/v1/seguimiento/estudiantes/{est1_id}/inicio", params={"cursor": "invalido"}).status_code == 422
    )

    visto = cli.post(f"/api/v1/seguimiento/estudiantes/{est1_id}/novedades/visto")
    assert visto.status_code == 200 and visto.json()["visto"] is True

    cursos = cli.get(f"/api/v1/seguimiento/estudiantes/{est1_id}/cursos")
    assert cursos.status_code == 200 and len(cursos.json()["cursos"]) >= 1
    asig_id = cursos.json()["cursos"][0]["asignatura_id"]
    assert cli.get(f"/api/v1/seguimiento/estudiantes/{est1_id}/cursos/{asig_id}").status_code == 200
    assert cli.get(f"/api/v1/seguimiento/estudiantes/{est1_id}/cursos/inexistente").status_code == 404


def test_seguimiento_apoderado_multi_hijo_por_uuid_real_y_pertenencia_da05():
    servicio, _, _, _, est1_id, est2_id = _armar()
    apo_id = str(uuid.uuid4())
    est_ajeno = uuid.uuid4()
    cli = crear_cliente(_app_seg("apoderado", servicio, apo_id=apo_id, hijos={str(est1_id), str(est2_id)}))

    h1 = cli.get(f"/api/v1/seguimiento/apoderados/{apo_id}/hijos/{est1_id}/inicio")
    h2 = cli.get(f"/api/v1/seguimiento/apoderados/{apo_id}/hijos/{est2_id}/inicio")
    assert h1.status_code == 200 and h1.json()["grado_seccion"] == "3.° B"
    assert h2.status_code == 200 and h2.json()["grado_seccion"] == "1.° A"

    assert cli.get(f"/api/v1/seguimiento/apoderados/{apo_id}/hijos/{est_ajeno}/inicio").status_code == 403


def test_seguimiento_avance_por_seccion_rf31_y_rbac():
    servicio, _, inst, tutor_id, est1_id, _ = _armar()

    cli_dir = crear_cliente(_app_seg("direccion", servicio))
    cli_sec = crear_cliente(_app_seg("secretariaAcademica", servicio))
    cli_tutor = crear_cliente(_app_seg("docente", servicio, personal_id=tutor_id))
    cli_aux = crear_cliente(_app_seg("auxiliar", servicio))

    assert cli_dir.get("/api/v1/seguimiento/secciones/avance").json()["total_secciones"] == 2
    assert cli_sec.get("/api/v1/seguimiento/secciones/avance").json()["total_secciones"] == 2
    assert cli_tutor.get("/api/v1/seguimiento/secciones/avance").json()["total_secciones"] == 1
    assert cli_tutor.get(f"/api/v1/seguimiento/secciones/{inst.sec1_id}/avance").status_code == 200
    assert cli_tutor.get(f"/api/v1/seguimiento/secciones/{inst.sec2_id}/avance").status_code == 403
    assert cli_aux.get("/api/v1/seguimiento/secciones/avance").status_code == 403

    app_sin_sesion = crear_app()
    app_sin_sesion.dependency_overrides[obtener_sesion_bd] = lambda: None
    sin_sesion = crear_cliente(app_sin_sesion)
    assert sin_sesion.get(f"/api/v1/seguimiento/estudiantes/{est1_id}/inicio").status_code == 401
    assert sin_sesion.get("/api/v1/seguimiento/secciones/avance").status_code == 401
