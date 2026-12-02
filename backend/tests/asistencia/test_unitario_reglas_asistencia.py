# Spec: asistencia · Requirement: Registro diario de asistencia por sección para el Auxiliar (RF19, HU11, AC04, AC07)
# Spec: asistencia · Requirement: Revisión y resolución de justificaciones escritas por el Auxiliar (RF19, RF20, RF18, AC04)  # noqa: E501
"""Pruebas unitarias puras de reglas y excepciones del módulo de asistencia (sin BD)."""

from datetime import date

import pytest

from app.modules.asistencia.exceptions import (
    AsistenciaError,
    CodigoAsistenciaInvalidoError,
    EstudianteFueraDeNominaError,
    IncidenciaNoEncontradaError,
    IncidenciaNoJustificableError,
    JustificacionNoEncontradaError,
    JustificacionYaResueltaError,
    RespuestaJustificacionInvalidaError,
)
from app.modules.asistencia.reglas import (
    CODIGOS_ASISTENCIA_VALIDOS,
    calcular_kpis_mensuales,
    codigo_bd_a_ui,
    codigo_ui_a_bd,
    estado_justificacion_bd_a_ui,
    etiqueta_codigo_asistencia,
    formatear_fecha_incidencia,
    puede_justificarse,
    validar_resolucion_justificacion,
)


@pytest.mark.parametrize(
    ("ui", "bd"),
    [
        ("P", "p"),
        ("T", "t"),
        ("F", "f"),
        ("FJ", "fj"),
        ("TJ", "tj"),
        ("FE", "fe"),
    ],
)
def test_conversion_bidireccional_codigos_permitidos(ui: str, bd: str):
    assert ui in CODIGOS_ASISTENCIA_VALIDOS
    assert codigo_ui_a_bd(ui) == bd
    assert codigo_ui_a_bd(ui.lower()) == bd
    assert codigo_bd_a_ui(bd) == ui
    assert etiqueta_codigo_asistencia(ui)


@pytest.mark.parametrize("invalido", ["", "X", "A", "AD", "PP", "1"])
def test_codigo_asistencia_invalido_lanza_422(invalido: str):
    with pytest.raises(CodigoAsistenciaInvalidoError) as exc:
        codigo_ui_a_bd(invalido)
    assert exc.value.estado_http == 422


def test_puede_justificarse_solo_en_f_o_t_sin_solicitud_previa():
    assert puede_justificarse("f", tiene_justificacion=False) is True
    assert puede_justificarse("t", tiene_justificacion=False) is True
    assert puede_justificarse("f", tiene_justificacion=True) is False
    assert puede_justificarse("t", tiene_justificacion=True) is False
    for codigo in ("p", "fj", "tj", "fe"):
        assert puede_justificarse(codigo, tiene_justificacion=False) is False


@pytest.mark.parametrize(
    ("codigo_actual", "codigo_esperado"),
    [("f", "fj"), ("t", "tj")],
)
def test_aprobar_justificacion_convierte_f_en_fj_y_t_en_tj(codigo_actual: str, codigo_esperado: str):
    nuevo_estado, nuevo_codigo, respuesta = validar_resolucion_justificacion(
        estado_actual="enRevision",
        codigo_registro_actual=codigo_actual,
        accion="aprobar",
        respuesta="Constancia médica recibida.",
    )
    assert nuevo_estado == "aprobada"
    assert nuevo_codigo == codigo_esperado
    assert respuesta == "Constancia médica recibida."


def test_rechazar_justificacion_exige_respuesta_minimo_5_caracteres_y_mantiene_codigo():
    with pytest.raises(RespuestaJustificacionInvalidaError) as exc_vacia:
        validar_resolucion_justificacion(
            estado_actual="enRevision",
            codigo_registro_actual="f",
            accion="rechazar",
            respuesta="   ",
        )
    assert exc_vacia.value.estado_http == 422

    with pytest.raises(RespuestaJustificacionInvalidaError) as exc_corta:
        validar_resolucion_justificacion(
            estado_actual="enRevision",
            codigo_registro_actual="t",
            accion="rechazar",
            respuesta="No",
        )
    assert exc_corta.value.estado_http == 422

    nuevo_estado, nuevo_codigo, respuesta = validar_resolucion_justificacion(
        estado_actual="enRevision",
        codigo_registro_actual="f",
        accion="rechazar",
        respuesta="No corresponde a la fecha registrada.",
    )
    assert nuevo_estado == "rechazada"
    assert nuevo_codigo == "f"
    assert respuesta == "No corresponde a la fecha registrada."


@pytest.mark.parametrize("estado_resuelto", ["aprobada", "rechazada"])
def test_bloquea_doble_resolucion_con_409(estado_resuelto: str):
    with pytest.raises(JustificacionYaResueltaError) as exc:
        validar_resolucion_justificacion(
            estado_actual=estado_resuelto,
            codigo_registro_actual="fj",
            accion="aprobar",
            respuesta="Intento duplicado.",
        )
    assert exc.value.estado_http == 409


def test_calcular_kpis_mensuales_excluye_feriados_y_formatea_porcentaje():
    kpis = calcular_kpis_mensuales(["p", "p", "p", "t", "f", "fj", "tj", "fe"])
    assert kpis == {
        "porcentaje": "86%",
        "presentes": 3,
        "tardanzas": 1,
        "faltas": 1,
        "justificadas": 2,
    }
    assert calcular_kpis_mensuales([])["porcentaje"] == "100%"
    assert calcular_kpis_mensuales(["fe"])["porcentaje"] == "100%"


def test_estado_justificacion_y_fecha_legible():
    assert estado_justificacion_bd_a_ui("enRevision") == "en_revision"
    assert estado_justificacion_bd_a_ui("aprobada") == "aprobada"
    assert estado_justificacion_bd_a_ui("rechazada") == "rechazada"
    assert formatear_fecha_incidencia(date(2026, 11, 4)) == "Mié 4 nov"


def test_excepciones_asistencia_declaran_metadatos_problem_details():
    errores = [
        (CodigoAsistenciaInvalidoError("x"), 422),
        (EstudianteFueraDeNominaError("x"), 422),
        (RespuestaJustificacionInvalidaError("x"), 422),
        (IncidenciaNoJustificableError("x"), 400),
        (IncidenciaNoEncontradaError("x"), 404),
        (JustificacionNoEncontradaError("x"), 404),
        (JustificacionYaResueltaError("x"), 409),
    ]
    for err, codigo in errores:
        assert isinstance(err, AsistenciaError)
        assert err.estado_http == codigo
        assert err.titulo and err.tipo
