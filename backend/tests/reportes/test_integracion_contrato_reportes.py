# Spec: plataforma-web · Requirement: Endpoint de verificación de salud y contratos OpenAPI (RC03, AC06)
# Spec: reportes · Requirement: Generación asíncrona e idempotente de libretas PDF en Cloud Storage privado (RF15, RF27, RF28, RF30, ADR-002, ADR-003, ADR-009)  # noqa: E501
# Spec: reportes · Requirement: Exportación de calificaciones SIAGIE y actas según alcance del rol (RF16, RC06, AC04, RF29)  # noqa: E501
# Spec: reportes · Requirement: Consulta y descarga temporal firmada de libreta multi-hijo para el apoderado (RF15, RF27, RF28, RC05, DA05)  # noqa: E501
"""Pruebas de integración HTTP de reportes y worker interno con almacenamiento local temporal."""

import logging
import uuid

from app.core.config import obtener_configuracion
from app.core.database import obtener_sesion_bd
from app.core.pertenencia import obtener_verificador_pertenencia, verificador_desde_mapa
from app.core.storage import AlmacenamientoLocal
from app.main import crear_app
from app.modules.identidad.dependencies import obtener_usuario_actual
from app.modules.matriculas.service import EstudianteActivoSeccion
from app.modules.reportes.dependencies import obtener_personal_docente_reportes, obtener_servicio_reportes
from app.modules.reportes.service import ServicioReportes
from tests.conftest import crear_app_prueba, crear_cliente
from tests.reportes.test_unitario_servicio_reportes import (
    EvaluacionReportesFalsa,
    InstitucionReportesFalsa,
    MatriculasReportesFalsa,
    RepoReportesFalso,
)

DOC_PERSONAL = uuid.UUID("00000000-0000-4000-8000-000000000301")


def _escenario_http(tmp_path):
    repo = RepoReportesFalso()
    inst = InstitucionReportesFalsa()
    est1 = EstudianteActivoSeccion(uuid.uuid4(), "Luis Ángel Quispe Huamán", "72458193", "05123487210042")
    est2 = EstudianteActivoSeccion(uuid.uuid4(), "Sofía Quispe Huamán", "78120046", "05123487210187")
    niveles = {
        (inst.sec_id, inst.t1.id): [
            {
                "estudiante_id": est1.estudiante_id,
                "competencia_id": inst.comp1_id,
                "nivel": "A",
                "conclusion": "",
                "confirmado": True,
            }
        ],
        (inst.sec_id, inst.t2.id): [
            {
                "estudiante_id": est1.estudiante_id,
                "competencia_id": inst.comp1_id,
                "nivel": "AD",
                "conclusion": "Destacado.",
                "confirmado": True,
            }
        ],
        (inst.sec_id, inst.t3.id): [],
    }
    storage = AlmacenamientoLocal(directorio_base=tmp_path, secreto_firma="secreto-http-reportes")
    servicio = ServicioReportes(
        repo,
        institucion=inst,
        matriculas=MatriculasReportesFalsa({inst.sec_id: [est1], inst.otra_sec_id: [est2]}),
        evaluacion=EvaluacionReportesFalsa(niveles),
        storage=storage,
    )
    return servicio, inst, est1, est2


def _app_para(rol: str, servicio: ServicioReportes, *, apo_id: str | None = None, hijos: set[str] | None = None):
    app = crear_app_prueba(rol=rol)
    app.dependency_overrides[obtener_servicio_reportes] = lambda: servicio
    if rol == "docente":
        app.dependency_overrides[obtener_personal_docente_reportes] = lambda: (
            app.dependency_overrides[obtener_usuario_actual](),
            DOC_PERSONAL,
        )
    if apo_id is not None and hijos is not None:
        app.dependency_overrides[obtener_verificador_pertenencia] = lambda: verificador_desde_mapa({apo_id: hijos})
    return app


def test_worker_interno_libretas_descarga_firmada_y_logs_portal_accesos(tmp_path, caplog):
    servicio, inst, est1, est2 = _escenario_http(tmp_path)
    app = _app_para("estudiante", servicio)
    cli = crear_cliente(app)

    # Worker sin token -> 401
    sin_tok = cli.post(
        "/api/v1/internal/tareas/reportes/libretas-lote",
        json={"trimestre_id": str(inst.t2.id), "seccion_id": str(inst.sec_id), "clave_idempotencia": "k1"},
    )
    assert sin_tok.status_code == 401

    # Worker con token local válido -> genera PDF en storage local
    token_local = obtener_configuracion().tareas_secret_local
    ok_lote = cli.post(
        "/api/v1/internal/tareas/reportes/libretas-lote",
        json={"trimestre_id": str(inst.t2.id), "seccion_id": str(inst.sec_id), "clave_idempotencia": "k1"},
        headers={"Authorization": f"Bearer {token_local}"},
    )
    assert ok_lote.status_code == 200
    assert ok_lote.json()["generadas"] == 1

    # Consulta libretas y descarga T2 publicada (900s + log en portal.accesos)
    libretas = cli.get(f"/api/v1/reportes/estudiantes/{est1.estudiante_id}/libretas")
    assert libretas.status_code == 200 and len(libretas.json()["trimestres"]) == 3

    with caplog.at_level(logging.INFO, logger="portal.accesos"):
        desc = cli.get(
            f"/api/v1/reportes/estudiantes/{est1.estudiante_id}/libretas/2/descarga",
            headers={"X-Forwarded-For": "181.65.22.14"},
        )
    assert desc.status_code == 200
    assert desc.json()["expira_en_segundos"] == 900
    assert any('"evento": "descargaLibreta"' in r.getMessage() for r in caplog.records)

    # T3 no publicada -> 409
    assert cli.get(f"/api/v1/reportes/estudiantes/{est1.estudiante_id}/libretas/3/descarga").status_code == 409

    # Apoderado: acceso válido a hijo propio y 403 DA05 a estudiante ajeno
    apo_id = str(uuid.uuid4())
    cli_apo = crear_cliente(_app_para("apoderado", servicio, apo_id=apo_id, hijos={str(est1.estudiante_id)}))
    assert (
        cli_apo.get(f"/api/v1/reportes/estudiantes/{est1.estudiante_id}/libretas?apoderado_id={apo_id}").status_code
        == 200
    )
    assert (
        cli_apo.get(f"/api/v1/reportes/estudiantes/{est2.estudiante_id}/libretas?apoderado_id={apo_id}").status_code
        == 403
    )


def test_reportes_exportacion_docente_e_institucional_alcance_y_409(tmp_path):
    servicio, inst, _, _ = _escenario_http(tmp_path)

    cli_doc = crear_cliente(_app_para("docente", servicio))
    resumen = cli_doc.get(f"/api/v1/reportes/docentes/{DOC_PERSONAL}/siagie")
    assert resumen.status_code == 200 and resumen.json()["asignatura"] == "Matemática"

    assert (
        cli_doc.post(
            f"/api/v1/reportes/docentes/{DOC_PERSONAL}/siagie/{inst.sec_id}/descarga",
            json={"trimestre_id": 1, "formato": "excel_siagie"},
        ).status_code
        == 200
    )
    assert (
        cli_doc.post(
            f"/api/v1/reportes/docentes/{DOC_PERSONAL}/siagie/{inst.sec_id}/descarga",
            json={"trimestre_id": 3, "formato": "excel_siagie"},
        ).status_code
        == 409
    )
    assert (
        cli_doc.post(
            f"/api/v1/reportes/docentes/{DOC_PERSONAL}/siagie/{inst.otra_sec_id}/descarga",
            json={"trimestre_id": 1, "formato": "excel_siagie"},
        ).status_code
        == 403
    )

    # Institucional (Dirección / Secretaría)
    cli_dir = crear_cliente(_app_para("direccion", servicio))
    assert cli_dir.get("/api/v1/reportes/institucional/siagie").status_code == 200
    acta = cli_dir.post(
        f"/api/v1/reportes/institucional/secciones/{inst.sec_id}/descarga",
        json={"trimestre_id": 2, "formato": "acta_preliminar"},
    )
    assert acta.status_code == 200 and acta.json()["nombre_archivo"].endswith(".pdf")

    # Docente no accede a institucional -> 403
    assert cli_doc.get("/api/v1/reportes/institucional/siagie").status_code == 403


def test_reportes_rechaza_401_sin_sesion_y_403_por_rol(tmp_path):
    app = crear_app()
    app.dependency_overrides[obtener_sesion_bd] = lambda: None
    sin_sesion = crear_cliente(app)
    est_id = uuid.uuid4()
    assert sin_sesion.get(f"/api/v1/reportes/estudiantes/{est_id}/libretas").status_code == 401
    assert sin_sesion.get("/api/v1/reportes/institucional/siagie").status_code == 401

    servicio, _, _, _ = _escenario_http(tmp_path)
    cli_est = crear_cliente(_app_para("estudiante", servicio))
    assert cli_est.get(f"/api/v1/reportes/docentes/{DOC_PERSONAL}/siagie").status_code == 403
    assert cli_est.get("/api/v1/reportes/institucional/siagie").status_code == 403
