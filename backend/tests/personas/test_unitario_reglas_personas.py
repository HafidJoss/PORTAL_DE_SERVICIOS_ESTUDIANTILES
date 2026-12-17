# Spec: personas · Requirement: Consulta filtrable, alta, edición y protección de cuentas por DNI (RF04, RF14, AC04)
"""Pruebas unitarias puras para las reglas de cuentas y roles (RF04, RF14, AC04)."""

from datetime import UTC, datetime

import pytest

from app.modules.personas.exceptions import (
    CuentaDuplicadaError,
    DatosCuentaInvalidosError,
    DatosVinculoInvalidosError,
    FichaEstudianteConflictoError,
    OperacionCuentaProtegidaError,
    VinculoConflictoError,
)
from app.modules.personas.reglas import (
    formatear_ultimo_acceso,
    puede_gestionar_rol,
    separar_nombre_completo,
    validar_cuenta_modificable,
    validar_datos_cuenta,
    validar_ficha,
    validar_vinculo,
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


class TestReglasFichaYVinculo:
    """Verifica reglas puras de ficha de estudiante y vínculo apoderado-estudiante (RF04, RF21)."""

    def test_validar_ficha_permite_sin_ficha_o_mismo_codigo(self) -> None:
        validar_ficha(ficha_existente=None, codigo="05123487210301", codigo_ocupado_por_otro=False)
        validar_ficha(ficha_existente="05123487210301", codigo="05123487210301", codigo_ocupado_por_otro=False)

    def test_validar_ficha_rechaza_codigo_distinto_o_de_otra_persona(self) -> None:
        with pytest.raises(FichaEstudianteConflictoError) as exc_distinto:
            validar_ficha(ficha_existente="05123487210301", codigo="05123487210999", codigo_ocupado_por_otro=False)
        assert exc_distinto.value.estado_http == 409

        with pytest.raises(FichaEstudianteConflictoError) as exc_otro:
            validar_ficha(ficha_existente=None, codigo="05123487210201", codigo_ocupado_por_otro=True)
        assert exc_otro.value.estado_http == 409

    def test_validar_vinculo_acepta_roles_y_ficha_validos(self) -> None:
        validar_vinculo(
            rol_apoderado="Apoderado",
            rol_estudiante="Estudiante",
            tiene_ficha=True,
            ya_vinculado=False,
        )

    def test_validar_vinculo_rechaza_roles_incorrectos(self) -> None:
        with pytest.raises(DatosVinculoInvalidosError) as exc_apo:
            validar_vinculo(
                rol_apoderado="Docente",
                rol_estudiante="Estudiante",
                tiene_ficha=True,
                ya_vinculado=False,
            )
        assert exc_apo.value.estado_http == 422

        with pytest.raises(DatosVinculoInvalidosError) as exc_est:
            validar_vinculo(
                rol_apoderado="Apoderado",
                rol_estudiante="Docente",
                tiene_ficha=True,
                ya_vinculado=False,
            )
        assert exc_est.value.estado_http == 422

    def test_validar_vinculo_rechaza_estudiante_sin_ficha_o_vinculo_duplicado(self) -> None:
        with pytest.raises(VinculoConflictoError, match="matrícula") as exc_sin_ficha:
            validar_vinculo(
                rol_apoderado="Apoderado",
                rol_estudiante="Estudiante",
                tiene_ficha=False,
                ya_vinculado=False,
            )
        assert exc_sin_ficha.value.estado_http == 409

        with pytest.raises(VinculoConflictoError) as exc_dup:
            validar_vinculo(
                rol_apoderado="Apoderado",
                rol_estudiante="Estudiante",
                tiene_ficha=True,
                ya_vinculado=True,
            )
        assert exc_dup.value.estado_http == 409
