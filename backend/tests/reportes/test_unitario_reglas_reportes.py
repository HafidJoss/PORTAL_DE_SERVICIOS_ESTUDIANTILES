# Spec: reportes · Requirement: Generación asíncrona e idempotente de libretas PDF en Cloud Storage privado (RF15, RF27, RF28, RF30, ADR-002, ADR-003, ADR-009)  # noqa: E501
# Spec: reportes · Requirement: Exportación de calificaciones SIAGIE y actas según alcance del rol (RF16, RC06, AC04, RF29)  # noqa: E501
"""Pruebas unitarias puras de reglas y excepciones del módulo de reportes (sin BD)."""

import uuid

import pytest

from app.modules.reportes.exceptions import (
    AlcanceExportacionDenegadoError,
    CierreIncompletoExportacionError,
    DocumentoNoDisponibleError,
    LibretaNoPublicadaError,
    ReportesError,
)
from app.modules.reportes.reglas import (
    clave_idempotencia_exportacion,
    clave_idempotencia_libreta,
    nombre_archivo_exportacion,
    nombre_archivo_libreta,
    validar_cierre_completo_para_exportar,
    validar_libreta_publicada,
)


def test_claves_idempotencia_reflejan_version_y_reapertura():
    t_id, s_id, e_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    k1 = clave_idempotencia_libreta(trimestre_id=t_id, estudiante_id=e_id, version_trimestre=1)
    k2 = clave_idempotencia_libreta(trimestre_id=t_id, estudiante_id=e_id, version_trimestre=2)
    assert k1 != k2
    assert str(t_id) in k1 and "v1" in k1 and "v2" in k2

    ke = clave_idempotencia_exportacion(
        trimestre_id=t_id, seccion_id=s_id, formato="excelSiagie", alcance="institucional", version_trimestre=3
    )
    assert "excelSiagie" in ke and "v3" in ke


def test_validar_libreta_publicada_rechaza_409_si_no_publicada():
    validar_libreta_publicada(publicada=True, nombre_trimestre="I Trimestre")
    with pytest.raises(LibretaNoPublicadaError) as exc:
        validar_libreta_publicada(publicada=False, nombre_trimestre="III Trimestre")
    assert exc.value.estado_http == 409


def test_validar_cierre_completo_rechaza_409_si_faltan_competencias():
    validar_cierre_completo_para_exportar(confirmadas=4, total=4, seccion="3.° B")
    with pytest.raises(CierreIncompletoExportacionError) as exc:
        validar_cierre_completo_para_exportar(confirmadas=2, total=4, seccion="3.° B")
    assert exc.value.estado_http == 409

    with pytest.raises(CierreIncompletoExportacionError):
        validar_cierre_completo_para_exportar(confirmadas=0, total=0, seccion="3.° B")


def test_nombres_de_archivo_libreta_y_exportacion():
    assert nombre_archivo_libreta(2, "05123487210042") == "libreta_T2_05123487210042.pdf"
    assert nombre_archivo_exportacion("excel_siagie", 3, "3.° B").endswith(".xlsx")
    assert nombre_archivo_exportacion("acta_preliminar", 2, "3.° B").endswith(".pdf")


def test_excepciones_reportes_declaran_metadatos_problem_details():
    for err, codigo in (
        (LibretaNoPublicadaError("x"), 409),
        (CierreIncompletoExportacionError("x"), 409),
        (DocumentoNoDisponibleError("x"), 404),
        (AlcanceExportacionDenegadoError("x"), 403),
    ):
        assert isinstance(err, ReportesError)
        assert err.estado_http == codigo
        assert err.titulo and err.tipo
