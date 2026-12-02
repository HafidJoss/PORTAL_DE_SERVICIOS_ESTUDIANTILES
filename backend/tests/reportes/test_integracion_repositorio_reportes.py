# Spec: reportes · Requirement: Generación asíncrona e idempotente de libretas PDF en Cloud Storage privado (RF15, RF27, RF28, RF30, ADR-002, ADR-003, ADR-009)  # noqa: E501
"""Integración de RepositorioReportesBD sobre PostgreSQL 16 real."""

import uuid
from datetime import UTC, date, datetime

import pytest

from app.modules.institucion.models import AnioLectivo, Seccion, Trimestre
from app.modules.reportes.repository import RepositorioReportesBD
from tests.fabricas import crear_cuenta

pytestmark = pytest.mark.integracion


def test_repositorio_libreta_y_exportacion_idempotentes_y_reapertura(sesion_bd):
    admin = crear_cuenta(sesion_bd, rol="administrador", documento="10456723")
    est = crear_cuenta(sesion_bd, rol="estudiante", documento="72458193", codigo_siagie="05123487210042")
    anio = AnioLectivo(anio=2026, fechaInicio=date(2026, 3, 2), fechaFin=date(2026, 12, 18), vigente=True)
    sesion_bd.add(anio)
    sesion_bd.flush()
    trim = Trimestre(
        anioLectivoId=anio.id,
        numero=1,
        nombre="I Trimestre",
        fechaInicio=date(2026, 3, 2),
        fechaFin=date(2026, 5, 29),
        estado="cerrado",
    )
    sec = Seccion(anioLectivoId=anio.id, nivel="secundaria", grado=3, letra="B")
    sesion_bd.add_all([trim, sec])
    sesion_bd.flush()

    repo = RepositorioReportesBD(sesion_bd)
    ahora = datetime(2026, 6, 5, 13, 0, tzinfo=UTC)
    ruta1 = uuid.uuid4()
    l1 = repo.guardar_libreta(
        estudiante_id=est.estudiante.id,
        trimestre_id=trim.id,
        seccion_id=sec.id,
        estado="publicado",
        ruta_storage_uuid=ruta1,
        clave_idempotencia=f"libreta:{trim.id}:{est.estudiante.id}:v1",
        generada_en=ahora,
        publicada_en=ahora,
    )
    ruta2 = uuid.uuid4()
    l2 = repo.guardar_libreta(
        estudiante_id=est.estudiante.id,
        trimestre_id=trim.id,
        seccion_id=sec.id,
        estado="publicado",
        ruta_storage_uuid=ruta2,
        clave_idempotencia=f"libreta:{trim.id}:{est.estudiante.id}:v2",
        generada_en=ahora,
        publicada_en=ahora,
    )
    assert l1.id == l2.id
    assert l2.rutaStorageUuid == ruta2

    e1 = repo.guardar_exportacion(
        seccion_id=sec.id,
        trimestre_id=trim.id,
        solicitado_por_id=admin.usuario.id,
        formato="excelSiagie",
        estado="generado",
        ruta_storage_uuid=uuid.uuid4(),
        clave_idempotencia=f"exp:excelSiagie:inst:{trim.id}:{sec.id}:v1",
        generado_en=ahora,
    )
    e2 = repo.guardar_exportacion(
        seccion_id=sec.id,
        trimestre_id=trim.id,
        solicitado_por_id=admin.usuario.id,
        formato="excelSiagie",
        estado="generado",
        ruta_storage_uuid=uuid.uuid4(),
        clave_idempotencia=f"exp:excelSiagie:inst:{trim.id}:{sec.id}:v1",
        generado_en=ahora,
    )
    assert e1.id == e2.id
