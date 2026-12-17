# Spec: matriculas · Requirement: Gestión del pool de estudiantes sin sección y movimiento por grado (RF21, HU13)
"""Pruebas unitarias puras para las reglas de matrícula y ubicación de estudiantes (RF21, HU13)."""

import pytest

from app.modules.matriculas.exceptions import (
    AsignacionGradoIncompatibleError,
    DatosMatriculaInvalidosError,
    MatriculaDuplicadaError,
    MatriculaNoEncontradaError,
    MatriculasError,
    MovimientoSeccionInvalidoError,
    PermisoMatriculaDenegadoError,
)
from app.modules.matriculas.reglas import (
    estado_bd_a_matricula,
    estado_matricula_a_bd,
    validar_asignacion_desde_pool,
    validar_codigo_siagie,
    validar_es_retiro_al_pool,
    validar_grado_para_nivel,
    validar_matricula_nueva,
    validar_movimiento_seccion,
    validar_permiso_matriculas,
)


class TestReglasMatriculas:
    """Verifica consistencia de nivel y grado al asignar o mover estudiantes."""

    def test_permite_asignar_estudiante_cuando_coinciden_nivel_y_grado(self) -> None:
        validar_asignacion_desde_pool(
            nivel_estudiante="Secundaria",
            grado_estudiante=1,
            nivel_seccion="Secundaria",
            grado_seccion=1,
        )

    def test_rechaza_asignacion_cuando_grado_o_nivel_no_coinciden(self) -> None:
        with pytest.raises(AsignacionGradoIncompatibleError, match="grado"):
            validar_asignacion_desde_pool(
                nivel_estudiante="Secundaria",
                grado_estudiante=4,
                nivel_seccion="Secundaria",
                grado_seccion=1,
            )
        with pytest.raises(AsignacionGradoIncompatibleError, match="nivel"):
            validar_asignacion_desde_pool(
                nivel_estudiante="Secundaria",
                grado_estudiante=1,
                nivel_seccion="Primaria",
                grado_seccion=1,
            )

    def test_permite_mover_a_otra_seccion_del_mismo_grado(self) -> None:
        validar_movimiento_seccion(
            seccion_origen_id="S3B",
            seccion_destino_id="S3A",
            nivel_origen="Secundaria",
            grado_origen=3,
            nivel_destino="Secundaria",
            grado_destino=3,
        )

    def test_rechaza_mover_a_la_misma_seccion_o_a_otro_grado(self) -> None:
        with pytest.raises(MovimientoSeccionInvalidoError, match="misma sección"):
            validar_movimiento_seccion(
                seccion_origen_id="S3B",
                seccion_destino_id="S3B",
                nivel_origen="Secundaria",
                grado_origen=3,
                nivel_destino="Secundaria",
                grado_destino=3,
            )
        with pytest.raises(MovimientoSeccionInvalidoError, match="mismo nivel y grado"):
            validar_movimiento_seccion(
                seccion_origen_id="S3B",
                seccion_destino_id="S4A",
                nivel_origen="Secundaria",
                grado_origen=3,
                nivel_destino="Secundaria",
                grado_destino=4,
            )

    @pytest.mark.parametrize(
        ("etiqueta", "estado_bd"),
        [
            ("Activo", "activo"),
            ("Retirado", "retirado"),
            ("Trasladado", "trasladado"),
        ],
    )
    def test_conversion_bidireccional_estado_matricula(self, etiqueta: str, estado_bd: str) -> None:
        assert estado_matricula_a_bd(etiqueta) == estado_bd
        assert estado_bd_a_matricula(estado_bd) == etiqueta

    def test_rechaza_estado_matricula_invalido(self) -> None:
        with pytest.raises(ValueError):
            estado_matricula_a_bd("Suspendido")
        with pytest.raises(ValueError):
            estado_bd_a_matricula("suspendido")

    def test_detecta_retiro_al_pool(self) -> None:
        assert validar_es_retiro_al_pool("__pool") is True
        assert validar_es_retiro_al_pool("S3A") is False
        assert validar_es_retiro_al_pool("") is False

    @pytest.mark.parametrize("rol", ["administrador", "secretariaAcademica"])
    def test_permite_operar_matriculas_a_administrador_y_secretaria(self, rol: str) -> None:
        validar_permiso_matriculas(rol)

    @pytest.mark.parametrize(
        "rol",
        ["direccion", "docente", "auxiliar", "apoderado", "estudiante"],
    )
    def test_rechaza_permiso_matriculas_a_otros_roles(self, rol: str) -> None:
        with pytest.raises(PermisoMatriculaDenegadoError) as exc_info:
            validar_permiso_matriculas(rol)
        assert exc_info.value.estado_http == 403

    def test_excepciones_matriculas_declaran_metadatos_problem_details(self) -> None:
        no_encontrada = MatriculaNoEncontradaError("No existe")
        denegada = PermisoMatriculaDenegadoError("Denegado")
        incompatible = AsignacionGradoIncompatibleError("Incompatible")
        mov_invalido = MovimientoSeccionInvalidoError("Inválido")

        assert isinstance(no_encontrada, MatriculasError)
        assert no_encontrada.estado_http == 404
        assert denegada.estado_http == 403
        assert incompatible.estado_http == 422
        assert mov_invalido.estado_http == 422
        for error in (no_encontrada, denegada, incompatible, mov_invalido):
            assert error.titulo
            assert error.tipo.startswith("https://portal.mariscal.edu.pe/problemas/")


class TestReglasRegistroMatricula:
    """Verifica código SIAGIE, rango grado-nivel y unicidad de matrícula del año (RF21)."""

    def test_validar_codigo_siagie_acepta_14_digitos_y_recorta_espacios(self) -> None:
        assert validar_codigo_siagie("05123487210301") == "05123487210301"
        assert validar_codigo_siagie("  05123487210301  ") == "05123487210301"

    @pytest.mark.parametrize("codigo", ["", "   ", "0512348721030", "051234872103012", "0512348721030A", "abc"])
    def test_validar_codigo_siagie_rechaza_formatos_invalidos(self, codigo: str) -> None:
        with pytest.raises(DatosMatriculaInvalidosError) as exc_info:
            validar_codigo_siagie(codigo)
        assert exc_info.value.estado_http == 422

    @pytest.mark.parametrize(
        ("nivel", "grado"),
        [
            ("Primaria", 1),
            ("Primaria", 6),
            ("primaria", 3),
            ("Secundaria", 1),
            ("Secundaria", 5),
            ("secundaria", 4),
        ],
    )
    def test_validar_grado_para_nivel_acepta_rangos_validos(self, nivel: str, grado: int) -> None:
        validar_grado_para_nivel(nivel, grado)

    @pytest.mark.parametrize(
        ("nivel", "grado"),
        [
            ("Primaria", 0),
            ("Primaria", 7),
            ("Secundaria", 0),
            ("Secundaria", 6),
            ("Inicial", 1),
        ],
    )
    def test_validar_grado_para_nivel_rechaza_fuera_de_rango(self, nivel: str, grado: int) -> None:
        with pytest.raises(DatosMatriculaInvalidosError) as exc_info:
            validar_grado_para_nivel(nivel, grado)
        assert exc_info.value.estado_http == 422

    def test_validar_matricula_nueva_permite_ausencia_y_rechaza_duplicada(self) -> None:
        validar_matricula_nueva(None)
        with pytest.raises(MatriculaDuplicadaError) as exc_info:
            validar_matricula_nueva(object())
        assert exc_info.value.estado_http == 409
