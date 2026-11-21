# Spec: identidad · Requirement: Autenticación en servidor con contraseña verificada y sesión en cookie segura (RF14, AC04)
"""Integración de la semilla de desarrollo: cuentas de demostración idempotentes sobre PostgreSQL."""

import pytest
from sqlalchemy import func, select

from app.core.seguridad import verificar_contrasena
from app.modules.identidad.models import AvisoPrivacidad, Usuario
from app.modules.personas.models import VinculoApoderado
from scripts.semilla_desarrollo import CUENTAS_DEMO, es_url_local, sembrar

pytestmark = pytest.mark.integracion


def test_sembrar_crea_cuentas_vinculos_y_aviso(sesion_bd):
    resumen = sembrar(sesion_bd, contrasena="Portal2026!")

    usuarios = {u.documento: u for u in sesion_bd.scalars(select(Usuario))}
    assert set(usuarios) == {cuenta.documento for cuenta in CUENTAS_DEMO}
    assert usuarios["10456723"].rol == "administrador"
    assert usuarios["10456723"].estado == "activa"
    assert verificar_contrasena(usuarios["40871256"].hashContrasena, "Portal2026!")
    assert usuarios["45876102"].estado == "pendiente"
    assert len(resumen.codigos_pendientes["45876102"]) == 6
    assert sesion_bd.scalar(select(func.count()).select_from(VinculoApoderado)) == 2
    assert sesion_bd.scalar(select(AvisoPrivacidad.numeroVersion)) == "2026.1"


def test_sembrar_dos_veces_no_duplica(sesion_bd):
    sembrar(sesion_bd, contrasena="Portal2026!")
    segundo = sembrar(sesion_bd, contrasena="Portal2026!")

    assert sesion_bd.scalar(select(func.count()).select_from(Usuario)) == len(CUENTAS_DEMO)
    assert sesion_bd.scalar(select(func.count()).select_from(VinculoApoderado)) == 2
    assert segundo.creadas == 0
    assert segundo.codigos_pendientes == {}


@pytest.mark.parametrize(
    ("url", "esperado"),
    [
        ("postgresql+psycopg://portalMigrador:x@localhost:5433/portal", True),
        ("postgresql+psycopg://portalMigrador:x@127.0.0.1:5432/portal", True),
        ("postgresql+psycopg://app:x@10.0.0.5:5432/portal", False),
        ("postgresql+psycopg://app:x@/portal?host=/cloudsql/proyecto:region:instancia", False),
    ],
)
def test_solo_se_permite_sembrar_en_bases_locales(url, esperado):
    assert es_url_local(url) is esperado
