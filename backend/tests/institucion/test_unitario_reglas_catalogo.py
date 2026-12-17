# Spec: institucion · Requirement: Gestión de secciones del catálogo escolar por nivel y grado (RF03, HU08)
"""Pruebas unitarias puras para las reglas de catálogo escolar (RF03, HU08)."""

import pytest

from app.modules.institucion.exceptions import (
    AreaConAsignacionesError,
    DatosCatalogoInvalidosError,
    SeccionConEstudiantesError,
    SeccionDuplicadaError,
)
from app.modules.institucion.reglas import (
    calcular_alerta_asignacion,
    calcular_alerta_seccion,
    enmascarar_documento,
    nivel_a_bd,
    nivel_bd_a_etiqueta,
    validar_cargo,
    validar_desactivacion_area,
    validar_eliminacion_seccion,
    validar_nueva_seccion,
    validar_titular_distinto_suplente,
)


class TestReglasSeccionesCatalogo:
    """Verifica creación segura en letras A–P y eliminación de secciones vacías."""

    def test_valida_creacion_en_letra_libre(self) -> None:
        letra = validar_nueva_seccion(
            nivel="Secundaria",
            grado=1,
            letra="p",
            letras_existentes=["A", "B", "C"],
        )
        assert letra == "P"

    def test_rechaza_letra_duplicada_en_el_mismo_grado(self) -> None:
        with pytest.raises(SeccionDuplicadaError, match="ya existe"):
            validar_nueva_seccion(
                nivel="Secundaria",
                grado=3,
                letra="B",
                letras_existentes=["A", "B"],
            )

    def test_rechaza_letra_fuera_del_rango_a_p(self) -> None:
        with pytest.raises(DatosCatalogoInvalidosError, match="A–P"):
            validar_nueva_seccion(
                nivel="Secundaria",
                grado=1,
                letra="Z",
                letras_existentes=[],
            )

    def test_rechaza_grado_fuera_de_rango_por_nivel(self) -> None:
        with pytest.raises(DatosCatalogoInvalidosError, match="grado"):
            validar_nueva_seccion(
                nivel="Secundaria",
                grado=6,
                letra="A",
                letras_existentes=[],
            )
        with pytest.raises(DatosCatalogoInvalidosError, match="grado"):
            validar_nueva_seccion(
                nivel="Primaria",
                grado=7,
                letra="A",
                letras_existentes=[],
            )

    def test_permite_eliminar_seccion_vacia(self) -> None:
        validar_eliminacion_seccion(cantidad_estudiantes=0)

    def test_bloquea_eliminacion_de_seccion_con_estudiantes(self) -> None:
        with pytest.raises(SeccionConEstudiantesError, match="estudiantes"):
            validar_eliminacion_seccion(cantidad_estudiantes=5)


class TestNivelYAlertasCatalogo:
    """Verifica conversión de nivel educativo BD ↔ UI y cálculo de alertas docentes (RF03, RF04)."""

    @pytest.mark.parametrize(
        ("nivel_bd", "etiqueta"),
        [
            ("primaria", "Primaria"),
            ("secundaria", "Secundaria"),
        ],
    )
    def test_conversion_bidireccional_nivel_educativo(self, nivel_bd: str, etiqueta: str) -> None:
        assert nivel_bd_a_etiqueta(nivel_bd) == etiqueta
        assert nivel_a_bd(etiqueta) == nivel_bd

    def test_rechaza_nivel_educativo_desconocido(self) -> None:
        with pytest.raises(ValueError):
            nivel_bd_a_etiqueta("inicial")
        with pytest.raises(ValueError):
            nivel_a_bd("Inicial")

    def test_alerta_sin_titular_ni_suplente(self) -> None:
        assert calcular_alerta_asignacion("", "") == "Sin docente titular asignado"
        assert calcular_alerta_asignacion(None, None) == "Sin docente titular asignado"

    def test_alerta_compatible_con_catalogo_actual(self) -> None:
        assert calcular_alerta_asignacion("", "Prof. Lucía Tineo Prado") == "Sin docente titular"
        alerta_licencia = calcular_alerta_asignacion("Prof. Miriam Huamaní Torres", "")
        assert alerta_licencia is not None
        assert "licencia" in alerta_licencia.lower()
        assert calcular_alerta_asignacion("Prof. Miriam Huamaní Torres", "Prof. Lucía Tineo Prado") is None
        assert calcular_alerta_asignacion("Prof. Julio Gamboa Rojas", "") is None


class TestValidarDesactivacionArea:
    """Un área solo se desactiva si no tiene docentes asignados en el año vigente (RF03)."""

    def test_permite_desactivar_sin_asignaciones(self) -> None:
        validar_desactivacion_area("Inglés como lengua extranjera", [])

    def test_rechaza_con_asignaciones_e_indica_las_secciones(self) -> None:
        with pytest.raises(AreaConAsignacionesError) as error:
            validar_desactivacion_area("Matemática", ["1.° A", "3.° B"])
        assert error.value.estado_http == 409
        assert "1.° A" in str(error.value)
        assert "3.° B" in str(error.value)


class TestIntegridadCargosYAlertasPlana:
    """Casos A6, A7, B3, B4 y E1 de la auditoría de secciones y plana docente."""

    def test_validar_cargo_acepta_cargos_validos_y_vacio_en_primaria(self) -> None:
        validar_cargo(campo="tutor", cargo="docente", permitido="docente")
        validar_cargo(campo="auxiliar", cargo="auxiliar", permitido="auxiliar")
        validar_cargo(campo="auxiliar", cargo=None, permitido="auxiliar", permitir_vacio=True)
        validar_cargo(campo="titular", cargo="docente", permitido="docente")
        validar_cargo(campo="suplente", cargo="docente", permitido="docente")

    @pytest.mark.parametrize(
        ("campo", "cargo", "permitido", "esperado"),
        [
            ("tutor", "auxiliar", "docente", "Docente"),
            ("tutor", "administrador", "docente", "Docente"),
            ("auxiliar", "docente", "auxiliar", "Auxiliar"),
            ("titular", "auxiliar", "docente", "Docente"),
            ("suplente", "auxiliar", "docente", "Docente"),
        ],
    )
    def test_validar_cargo_rechaza_cargos_incompatibles_con_422(
        self, campo: str, cargo: str, permitido: str, esperado: str
    ) -> None:
        with pytest.raises(DatosCatalogoInvalidosError, match=esperado) as error:
            validar_cargo(campo=campo, cargo=cargo, permitido=permitido)
        assert error.value.estado_http == 422

    def test_validar_cargo_rechaza_auxiliar_vacio_si_es_obligatorio(self) -> None:
        with pytest.raises(DatosCatalogoInvalidosError, match="Auxiliar"):
            validar_cargo(campo="auxiliar", cargo=None, permitido="auxiliar", permitir_vacio=False)

    def test_validar_titular_distinto_suplente(self) -> None:
        validar_titular_distinto_suplente("id-1", "id-2")
        validar_titular_distinto_suplente("id-1", None)
        validar_titular_distinto_suplente(None, None)
        with pytest.raises(DatosCatalogoInvalidosError, match="distintos") as error:
            validar_titular_distinto_suplente("id-1", "id-1")
        assert error.value.estado_http == 422

    def test_alertas_priorizan_bloqueado_y_cargo_no_corresponde(self) -> None:
        assert (
            calcular_alerta_asignacion(
                "Prof. Miriam Huamaní Torres",
                None,
                titular_estado="bloqueada",
                titular_cargo="docente",
            )
            == "Docente bloqueado"
        )
        assert (
            calcular_alerta_asignacion(
                "Julio Gamboa",
                "Lucía Tineo",
                titular_estado="activa",
                suplente_estado="bloqueada",
                titular_cargo="docente",
                suplente_cargo="docente",
            )
            == "Docente bloqueado"
        )
        assert (
            calcular_alerta_asignacion(
                "Héctor Palomino",
                None,
                titular_estado="activa",
                titular_cargo="auxiliar",
            )
            == "Cargo no corresponde"
        )
        assert calcular_alerta_seccion(tutor_estado="bloqueada", tutor_cargo="docente") == "Tutor(a) bloqueado"
        assert calcular_alerta_seccion(auxiliar_estado="bloqueada", auxiliar_cargo="auxiliar") == "Auxiliar bloqueado"
        assert calcular_alerta_seccion(tutor_estado="activa", tutor_cargo="auxiliar") == "Cargo no corresponde"
        assert calcular_alerta_seccion(tutor_estado="activa", tutor_cargo="docente") is None
        assert enmascarar_documento("41257836") == "****7836"
