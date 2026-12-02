# Spec: institucion · Requirement: Gestión del ciclo de vida de trimestres, publicación de libreta y reapertura excepcional (RF05, RF27, RF30)  # noqa: E501
"""Pruebas unitarias puras para las reglas del ciclo de vida de trimestres (RF05, RF27, RF30)."""

import pytest

from app.modules.institucion.exceptions import (
    ConflictoVersionTrimestreError,
    DatosReaperturaInvalidosError,
    InstitucionError,
    PermisoInstitucionDenegadoError,
    RecursoInstitucionNoEncontradoError,
    TransicionTrimestreInvalidaError,
)
from app.modules.institucion.reglas import (
    estado_bd_a_trimestre,
    estado_trimestre_a_bd,
    siguiente_hito_trimestre,
    validar_permiso_publicacion,
    validar_permiso_transicion,
    validar_publicacion_libreta,
    validar_transicion_trimestre,
)


class TestTransicionesTrimestre:
    """Verifica el flujo secuencial Aperturado -> En Evaluación -> Cierre Preliminar -> Cerrado."""

    def test_iniciar_evaluacion_desde_aperturado(self) -> None:
        nuevo_estado, es_reapertura = validar_transicion_trimestre(
            estado_actual="Aperturado",
            accion="iniciar_evaluacion",
        )
        assert nuevo_estado == "En Evaluación"
        assert es_reapertura is False

    def test_pasar_a_cierre_preliminar_desde_en_evaluacion(self) -> None:
        nuevo_estado, es_reapertura = validar_transicion_trimestre(
            estado_actual="En Evaluación",
            accion="cierre_preliminar",
        )
        assert nuevo_estado == "Cierre Preliminar"
        assert es_reapertura is False

    def test_cerrar_trimestre_desde_cierre_preliminar(self) -> None:
        nuevo_estado, es_reapertura = validar_transicion_trimestre(
            estado_actual="Cierre Preliminar",
            accion="cerrar",
        )
        assert nuevo_estado == "Cerrado"
        assert es_reapertura is False

    def test_rechaza_salto_directo_en_evaluacion_a_cerrado(self) -> None:
        with pytest.raises(TransicionTrimestreInvalidaError):
            validar_transicion_trimestre(
                estado_actual="En Evaluación",
                accion="cerrar",
            )

    def test_rechaza_reabrir_trimestre_que_no_esta_cerrado(self) -> None:
        with pytest.raises(TransicionTrimestreInvalidaError):
            validar_transicion_trimestre(
                estado_actual="En Evaluación",
                accion="reabrir",
                motivo="Corrección solicitada por docente de 4.° C",
            )


class TestReaperturaTrimestre:
    """Verifica las reglas excepcionales de reapertura (RF30)."""

    def test_reabrir_sin_acta_emitida_con_motivo_valido(self) -> None:
        nuevo_estado, es_reapertura = validar_transicion_trimestre(
            estado_actual="Cerrado",
            accion="reabrir",
            motivo="Corrección del nivel de 2 estudiantes de 4.° C en Matemática",
            acta_emitida_siagie=False,
        )
        assert nuevo_estado == "Cierre Preliminar"
        assert es_reapertura is True

    def test_reabrir_con_acta_emitida_y_oficio_ugel_valido(self) -> None:
        nuevo_estado, es_reapertura = validar_transicion_trimestre(
            estado_actual="Cerrado",
            accion="reabrir",
            motivo="Corrección por error de registro autorizado por Dirección",
            acta_emitida_siagie=True,
            documento_ugel="Oficio N.° 0345-2026-UGEL-HGA",
        )
        assert nuevo_estado == "Cierre Preliminar"
        assert es_reapertura is True

    def test_rechaza_reapertura_con_motivo_menor_a_15_caracteres(self) -> None:
        with pytest.raises(DatosReaperturaInvalidosError, match="15 caracteres"):
            validar_transicion_trimestre(
                estado_actual="Cerrado",
                accion="reabrir",
                motivo="Error breve",
            )

    def test_rechaza_reapertura_con_acta_emitida_sin_documento_ugel(self) -> None:
        with pytest.raises(DatosReaperturaInvalidosError, match="UGEL"):
            validar_transicion_trimestre(
                estado_actual="Cerrado",
                accion="reabrir",
                motivo="Corrección de nivel en 4.° C tras emisión de acta oficial",
                acta_emitida_siagie=True,
                documento_ugel="   ",
            )


class TestPublicacionLibreta:
    """Verifica las reglas de publicación oficial de libreta (RF27)."""

    def test_permite_publicar_libreta_cuando_trimestre_cerrado_y_no_publicada(self) -> None:
        validar_publicacion_libreta(estado_actual="Cerrado", libreta_publicada=False)

    def test_rechaza_publicar_libreta_si_trimestre_no_cerrado(self) -> None:
        with pytest.raises(TransicionTrimestreInvalidaError):
            validar_publicacion_libreta(estado_actual="En Evaluación", libreta_publicada=False)

    def test_rechaza_publicar_libreta_si_ya_fue_publicada(self) -> None:
        with pytest.raises(TransicionTrimestreInvalidaError):
            validar_publicacion_libreta(estado_actual="Cerrado", libreta_publicada=True)


class TestPermisosTrimestre:
    """Verifica permisos por rol para transiciones, reapertura y publicación de libreta (RF05, RF27, RF30, AC04)."""

    @pytest.mark.parametrize(
        "accion",
        ["iniciar_evaluacion", "cierre_preliminar", "cerrar", "reabrir"],
    )
    def test_administrador_tiene_permiso_en_todas_las_acciones(self, accion: str) -> None:
        validar_permiso_transicion("administrador", accion)

    def test_direccion_puede_reabrir_trimestre(self) -> None:
        validar_permiso_transicion("direccion", "reabrir")

    @pytest.mark.parametrize(
        "accion",
        ["iniciar_evaluacion", "cierre_preliminar", "cerrar"],
    )
    def test_direccion_es_rechazada_en_transiciones_regulares(self, accion: str) -> None:
        with pytest.raises(PermisoInstitucionDenegadoError) as exc_info:
            validar_permiso_transicion("direccion", accion)
        assert exc_info.value.estado_http == 403

    @pytest.mark.parametrize(
        "rol",
        ["secretariaAcademica", "docente", "auxiliar", "apoderado", "estudiante"],
    )
    @pytest.mark.parametrize(
        "accion",
        ["iniciar_evaluacion", "cierre_preliminar", "cerrar", "reabrir"],
    )
    def test_otros_roles_rechazados_en_cualquier_transicion(self, rol: str, accion: str) -> None:
        with pytest.raises(PermisoInstitucionDenegadoError) as exc_info:
            validar_permiso_transicion(rol, accion)
        assert exc_info.value.estado_http == 403

    @pytest.mark.parametrize("rol", ["administrador", "direccion"])
    def test_administrador_y_direccion_pueden_publicar_libreta(self, rol: str) -> None:
        validar_permiso_publicacion(rol)

    @pytest.mark.parametrize(
        "rol",
        ["secretariaAcademica", "docente", "auxiliar", "apoderado", "estudiante"],
    )
    def test_otros_roles_rechazados_al_publicar_libreta(self, rol: str) -> None:
        with pytest.raises(PermisoInstitucionDenegadoError) as exc_info:
            validar_permiso_publicacion(rol)
        assert exc_info.value.estado_http == 403


class TestConversionesYHitosTrimestre:
    """Verifica mapeo bidireccional BD ↔ UI, hitos descriptivos y metadatos de excepciones."""

    @pytest.mark.parametrize(
        ("estado_bd", "etiqueta"),
        [
            ("aperturado", "Aperturado"),
            ("enEvaluacion", "En Evaluación"),
            ("cierrePreliminar", "Cierre Preliminar"),
            ("cerrado", "Cerrado"),
        ],
    )
    def test_conversion_bidireccional_estado_trimestre(self, estado_bd: str, etiqueta: str) -> None:
        assert estado_bd_a_trimestre(estado_bd) == etiqueta
        assert estado_trimestre_a_bd(etiqueta) == estado_bd

    def test_rechaza_estado_trimestre_desconocido(self) -> None:
        with pytest.raises(ValueError):
            estado_bd_a_trimestre("desconocido")
        with pytest.raises(ValueError):
            estado_trimestre_a_bd("Desconocido")

    def test_siguiente_hito_trimestre_devuelve_texto_descriptivo(self) -> None:
        hito_aperturado = siguiente_hito_trimestre("Aperturado", False, 1)
        hito_eval = siguiente_hito_trimestre("En Evaluación", False, 3)
        hito_cierre_pre = siguiente_hito_trimestre("Cierre Preliminar", False, 3)
        hito_cerrado_sin_lib = siguiente_hito_trimestre("Cerrado", False, 2)
        hito_cerrado_pub = siguiente_hito_trimestre("Cerrado", True, 1)

        assert hito_aperturado and "evaluación" in hito_aperturado.lower()
        assert hito_eval and "cierre preliminar" in hito_eval.lower()
        assert hito_cierre_pre and "cierre" in hito_cierre_pre.lower()
        assert hito_cerrado_sin_lib and "publicar" in hito_cerrado_sin_lib.lower()
        assert hito_cerrado_pub and "publicada" in hito_cerrado_pub.lower()

    def test_excepciones_heredan_de_institucion_error_con_problem_details(self) -> None:
        conflicto = ConflictoVersionTrimestreError("Versión desactualizada")
        no_encontrado = RecursoInstitucionNoEncontradoError("No existe")
        permiso = PermisoInstitucionDenegadoError("Denegado")

        for error, codigo, titulo in [
            (conflicto, 409, "Conflicto de edición concurrente"),
            (no_encontrado, 404, "Recurso no encontrado"),
            (permiso, 403, "Permiso denegado"),
        ]:
            assert isinstance(error, InstitucionError)
            assert error.estado_http == codigo
            assert error.titulo == titulo
            assert error.tipo.startswith("https://portal.mariscal.edu.pe/problemas/")
