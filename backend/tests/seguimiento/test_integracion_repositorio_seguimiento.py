# Spec: seguimiento · Requirement: Composición real de seguimiento multi-hijo, cursor en novedades y última visita (RF01, RF26, DA05, ADR-006)  # noqa: E501
"""Integración de RepositorioSeguimientoBD sobre PostgreSQL 16 real (upsert en ultimaVisita)."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select

from app.modules.seguimiento.models import UltimaVisita
from app.modules.seguimiento.repository import RepositorioSeguimientoBD
from tests.fabricas import crear_cuenta

pytestmark = pytest.mark.integracion


def test_upsert_atomico_ultima_visita_actualiza_sin_duplicar(sesion_bd):
    est = crear_cuenta(sesion_bd, rol="estudiante", documento="72458193", codigo_siagie="05123487210042")
    repo = RepositorioSeguimientoBD(sesion_bd)

    assert repo.obtener_ultima_visita(est.usuario.id, est.estudiante.id) is None

    t1 = datetime(2026, 11, 10, 10, 0, tzinfo=UTC)
    t2 = datetime(2026, 11, 12, 15, 30, tzinfo=UTC)
    repo.registrar_ultima_visita(est.usuario.id, est.estudiante.id, t1)
    repo.registrar_ultima_visita(est.usuario.id, est.estudiante.id, t2)

    assert repo.obtener_ultima_visita(est.usuario.id, est.estudiante.id) == t2
    assert sesion_bd.scalar(select(func.count()).select_from(UltimaVisita)) == 1
