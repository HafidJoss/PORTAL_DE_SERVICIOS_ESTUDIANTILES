# Spec: personas · Requirement: Consulta filtrable, alta, edición y protección de cuentas por DNI (RF04, RF14, AC04)
"""Pruebas unitarias puras para las reglas de cuentas y roles (RF04, RF14, AC04)."""

from datetime import UTC, datetime

import pytest

from app.modules.personas.exceptions import (
    CuentaDuplicadaError,
    DatosCuentaInvalidosError,
    OperacionCuentaProtegidaError,
)
from app.modules.personas.reglas import (
    formatear_ultimo_acceso,
    puede_gestionar_rol,
    separar_nombre_completo,
    validar_cuenta_modificable,
    validar_datos_cuenta,
)


class TestReglasCuentas:
    """Verifica validaciones de nombres, DNI único, rol y protección de Administrador."""

    def test_valida_datos_correctos_y_normaliza_espacios(self) -> None:
        nombre, dni, rol = validar_datos_cuenta(
            nombre="  Juana   Ccori Flores ",
            dni="41522870",
            rol="Apoderado",
            dnis_existentes=["10456723"],
        )
        assert nombre == "Juana Ccori Flores"
        assert dni == "41522870"
        assert rol == "Apoderado"

    def test_rechaza_nombre_con_menos_de_dos_palabras(self) -> None:
        with pytest.raises(DatosCuentaInvalidosError, match="nombres y apellidos"):
            validar_datos_cuenta(
                nombre="Juana",
                dni="41522870",
                rol="Apoderado",
                dnis_existentes=[],
            )

    def test_rechaza_dni_invalido_o_duplicado(self) -> None:
        with pytest.raises(DatosCuentaInvalidosError, match="8 dígitos"):
            validar_datos_cuenta(
                nombre="Juana Ccori",
                dni="1234",
                rol="Apoderado",
                dnis_existentes=[],
            )
        with pytest.raises(CuentaDuplicadaError, match="Ya existe"):
            validar_datos_cuenta(
                nombre="Juana Ccori",
                dni="41522870",
                rol="Apoderado",
                dnis_existentes=["41522870"],
            )

    def test_rechaza_crear_rol_administrador_desde_alta_estandar(self) -> None:
        with pytest.raises(DatosCuentaInvalidosError, match="Administrador"):
            validar_datos_cuenta(
                nombre="Otro Admin",
                dni="44556677",
                rol="Administrador",
                dnis_existentes=[],
            )

    def test_protege_cuenta_administrador_contra_modificaciones(self) -> None:
        validar_cuenta_modificable("Docente")
        with pytest.raises(OperacionCuentaProtegidaError, match="Administrador"):
            validar_cuenta_modificable("Administrador")


class TestPermisosPorRol:
    """RF14: Secretaría no gestiona cuentas de Administrador ni de Dirección."""

    @pytest.mark.parametrize("actor", ["Administrador", "Dirección", "Secretaría Académica"])
    def test_personal_autorizado_gestiona_roles_operativos(self, actor) -> None:
        for objetivo in ("Docente", "Auxiliar", "Apoderado", "Estudiante"):
            assert puede_gestionar_rol(actor, objetivo)

    def test_secretaria_no_gestiona_administrador_ni_direccion(self) -> None:
        assert not puede_gestionar_rol("Secretaría Académica", "Dirección")
        assert not puede_gestionar_rol("Secretaría Académica", "Administrador")

    def test_administrador_y_direccion_gestionan_direccion(self) -> None:
        assert puede_gestionar_rol("Administrador", "Dirección")
        assert puede_gestionar_rol("Dirección", "Dirección")

    @pytest.mark.parametrize("actor", ["Docente", "Auxiliar", "Apoderado", "Estudiante"])
    def test_otros_roles_no_gestionan_cuentas(self, actor) -> None:
        assert not puede_gestionar_rol(actor, "Apoderado")


class TestPresentacionDeCuentas:
    @pytest.mark.parametrize(
        ("completo", "esperado"),
        [
            ("Pedro Quispe Lapa", ("Pedro", "Quispe Lapa")),
            ("Luis Ángel Quispe Huamán", ("Luis Ángel", "Quispe Huamán")),
            ("Ana Torres", ("Ana", "Torres")),
        ],
    )
    def test_separar_nombre_completo(self, completo, esperado) -> None:
        assert separar_nombre_completo(completo) == esperado

    def test_formatear_ultimo_acceso_relativo_en_hora_de_lima(self) -> None:
        ahora = datetime(2026, 11, 20, 15, 0, tzinfo=UTC)  # 10:00 en Lima

        assert formatear_ultimo_acceso(None, ahora=ahora) == "—"
        assert formatear_ultimo_acceso(datetime(2026, 11, 20, 12, 58, tzinfo=UTC), ahora=ahora) == "Hoy, 07:58"
        assert formatear_ultimo_acceso(datetime(2026, 11, 19, 23, 40, tzinfo=UTC), ahora=ahora) == "Ayer, 18:40"
        assert formatear_ultimo_acceso(datetime(2026, 11, 6, 15, 0, tzinfo=UTC), ahora=ahora) == "6 nov"
