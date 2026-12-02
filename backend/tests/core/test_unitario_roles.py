# Spec: identidad · Requirement: Autenticación en servidor con contraseña verificada y sesión en cookie segura (RF14, AC04)  # noqa: E501
"""Pruebas unitarias del mapeo entre la etiqueta de rol del contrato y el valor físico de enumRol."""

import pytest

from app.core.roles import ROLES, etiqueta_rol, valor_rol
from app.modules.identidad.models import ENUM_ROL


def test_hay_siete_roles_alineados_con_el_enum_fisico():
    assert len(ROLES) == 7
    assert set(ROLES) == set(ENUM_ROL.enums)


@pytest.mark.parametrize(
    ("etiqueta", "valor"),
    [
        ("Administrador", "administrador"),
        ("Dirección", "direccion"),
        ("Secretaría Académica", "secretariaAcademica"),
        ("Docente", "docente"),
        ("Auxiliar", "auxiliar"),
        ("Apoderado", "apoderado"),
        ("Estudiante", "estudiante"),
    ],
)
def test_mapeo_ida_y_vuelta(etiqueta, valor):
    assert valor_rol(etiqueta) == valor
    assert etiqueta_rol(valor) == etiqueta


def test_rol_desconocido_lanza_error():
    with pytest.raises(ValueError):
        valor_rol("Superusuario")
    with pytest.raises(ValueError):
        etiqueta_rol("superusuario")
