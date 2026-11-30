# Spec: institucion · Requirement: Gestión de secciones del catálogo escolar por nivel y grado (RF03, HU08)
"""Pruebas unitarias puras para las reglas de catálogo escolar (RF03, HU08)."""

import pytest

from app.modules.institucion.exceptions import (
    DatosCatalogoInvalidosError,
    SeccionConEstudiantesError,
    SeccionDuplicadaError,
)
from app.modules.institucion.reglas import (
    calcular_alerta_asignacion,
    nivel_a_bd,
    nivel_bd_a_etiqueta,
    validar_eliminacion_seccion,
    validar_nueva_seccion,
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
