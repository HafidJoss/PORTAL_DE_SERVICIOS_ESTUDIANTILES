# Spec: evaluacion · Requirement: Motor CNEB de mediana cualitativa y conclusiones descriptivas en servidor (RF07, RF08, RF22)  # noqa: E501
# Spec: evaluacion · Requirement: Cierre de trimestre, cierre anual y cálculo de situación final (RF05, RF08, RF28, ADR-009)  # noqa: E501
"""Pruebas unitarias puras del motor CNEB bajo patrón Strategy en evaluacion/reglas.py."""

import uuid

import pytest

from app.modules.evaluacion.exceptions import (
    ConflictoVersionError,
    EvaluacionError,
    PeriodoCerradoError,
    RecursoEvaluacionNoEncontradoError,
    ValidacionCnebError,
)
from app.modules.evaluacion.reglas import (
    EvaluacionCompetenciaAnual,
    calcular_mediana_cualitativa,
    calcular_situacion_final_anual,
    nivel_bd_a_ui,
    nivel_ui_a_bd,
    situacion_bd_a_ui,
    validar_conclusion_descriptiva,
    validar_permiso_etapa_trimestre,
    validar_situacion_final_manual,
)


@pytest.mark.parametrize(
    ("niveles", "esperado"),
    [
        (["AD"], "AD"),
        (["C", "A", "AD"], "A"),
        (["AD", "A", "B", "C"], "B"),  # par: índice (4-1)//2 = 1 -> B en [C, B, A, AD]
        (["A", "AD", "A", "AD"], "A"),  # par: [A, A, AD, AD] -> A
        (["C", "C", "A", "AD"], "C"),
        (["a", "ad", "a"], "A"),
        ([], None),
    ],
)
def test_mediana_cualitativa_pares_e_impares_sin_promedios_numericos(niveles: list[str], esperado: str | None):
    assert calcular_mediana_cualitativa(niveles) == esperado


@pytest.mark.parametrize("invalido", ["18", "20", "0", "E", "X", ""])
def test_rechaza_escala_vigesimal_o_nivel_desconocido(invalido: str):
    with pytest.raises(ValidacionCnebError) as exc:
        nivel_ui_a_bd(invalido)
    assert exc.value.estado_http == 422


def test_conversion_niveles_y_situacion_bidireccional():
    for ui, bd in (("AD", "ad"), ("A", "a"), ("B", "b"), ("C", "c")):
        assert nivel_ui_a_bd(ui) == bd
        assert nivel_bd_a_ui(bd) == ui
    assert situacion_bd_a_ui("pro") == "PRO"
    assert situacion_bd_a_ui("per") == "PER"
    assert situacion_bd_a_ui("rr") == "RR"


@pytest.mark.parametrize(
    ("estado", "operacion", "permitido"),
    [
        ("enEvaluacion", "seguimiento_diario", True),
        ("enEvaluacion", "cierre_competencia", True),
        ("enEvaluacion", "cierre_trimestre", False),
        ("cierrePreliminar", "seguimiento_diario", False),
        ("cierrePreliminar", "cierre_competencia", True),
        ("cierrePreliminar", "cierre_trimestre", True),
        ("aperturado", "seguimiento_diario", False),
        ("aperturado", "cierre_competencia", False),
        ("cerrado", "seguimiento_diario", False),
        ("cerrado", "cierre_competencia", False),
        ("cerrado", "cierre_trimestre", False),
    ],
)
def test_matriz_permisos_por_estado_del_trimestre(estado: str, operacion: str, permitido: bool):
    if permitido:
        validar_permiso_etapa_trimestre(estado, operacion)
    else:
        with pytest.raises(PeriodoCerradoError) as exc:
            validar_permiso_etapa_trimestre(estado, operacion)
        assert exc.value.estado_http == 409


def test_strategy_conclusiones_primaria_y_secundaria_y_doble_c():
    # Primaria exige conclusión en B y C; opcional en A/AD
    assert validar_conclusion_descriptiva(nivel_educativo="Primaria", nivel_actual="A", conclusion=None) == ""
    with pytest.raises(ValidacionCnebError):
        validar_conclusion_descriptiva(nivel_educativo="Primaria", nivel_actual="B", conclusion="Corto")
    assert (
        validar_conclusion_descriptiva(
            nivel_educativo="Primaria",
            nivel_actual="B",
            conclusion="Requiere reforzar lectura comprensiva en casa.",
        )
        == "Requiere reforzar lectura comprensiva en casa."
    )

    # Secundaria exige conclusión solo en C; opcional en B/A/AD
    assert validar_conclusion_descriptiva(nivel_educativo="Secundaria", nivel_actual="B", conclusion=None) == ""
    with pytest.raises(ValidacionCnebError):
        validar_conclusion_descriptiva(nivel_educativo="Secundaria", nivel_actual="C", conclusion="")

    # Doble C consecutiva exige explicación explícita de falta de avance (>= 20 chars)
    with pytest.raises(ValidacionCnebError) as exc_doble_c:
        validar_conclusion_descriptiva(
            nivel_educativo="Secundaria",
            nivel_actual="C",
            nivel_trimestre_anterior="C",
            conclusion="Requiere apoyo.",
        )
    assert exc_doble_c.value.estado_http == 422

    valida_doble_c = validar_conclusion_descriptiva(
        nivel_educativo="Secundaria",
        nivel_actual="C",
        nivel_trimestre_anterior="C",
        conclusion="No mostró avance por inasistencias reiteradas y falta de entrega de prácticas.",
    )
    assert "No mostró avance" in valida_doble_c


def test_strategy_situacion_final_excluye_transversales_y_evalua_por_nivel_y_grado():
    # Transversales en C NO afectan la promoción (PRO)
    comps_promovido = [
        EvaluacionCompetenciaAnual(uuid.uuid4(), "AD", es_transversal=False),
        EvaluacionCompetenciaAnual(uuid.uuid4(), "A", es_transversal=False),
        EvaluacionCompetenciaAnual(uuid.uuid4(), "A", es_transversal=False),
        EvaluacionCompetenciaAnual(uuid.uuid4(), "C", es_transversal=True),
        EvaluacionCompetenciaAnual(uuid.uuid4(), "C", es_transversal=True),
    ]
    assert calcular_situacion_final_anual(nivel_educativo="Secundaria", grado=3, evaluaciones=comps_promovido) == "pro"

    # Primaria 1.° grado: promoción automática guiada
    comps_prim1 = [EvaluacionCompetenciaAnual(uuid.uuid4(), "C", es_transversal=False)]
    assert calcular_situacion_final_anual(nivel_educativo="Primaria", grado=1, evaluaciones=comps_prim1) == "pro"

    # Primaria 4.° y Secundaria 3.°: >= 50% en C -> permanencia (PER)
    comps_per = [
        EvaluacionCompetenciaAnual(uuid.uuid4(), "C", es_transversal=False),
        EvaluacionCompetenciaAnual(uuid.uuid4(), "C", es_transversal=False),
        EvaluacionCompetenciaAnual(uuid.uuid4(), "A", es_transversal=False),
    ]
    assert calcular_situacion_final_anual(nivel_educativo="Primaria", grado=4, evaluaciones=comps_per) == "per"
    assert calcular_situacion_final_anual(nivel_educativo="Secundaria", grado=3, evaluaciones=comps_per) == "per"

    # Secundaria 5.° con una C -> recuperación pedagógica (RR)
    comps_rr = [
        EvaluacionCompetenciaAnual(uuid.uuid4(), "A", es_transversal=False),
        EvaluacionCompetenciaAnual(uuid.uuid4(), "A", es_transversal=False),
        EvaluacionCompetenciaAnual(uuid.uuid4(), "B", es_transversal=False),
        EvaluacionCompetenciaAnual(uuid.uuid4(), "C", es_transversal=False),
    ]
    assert calcular_situacion_final_anual(nivel_educativo="Secundaria", grado=5, evaluaciones=comps_rr) == "rr"


def test_decision_manual_situacion_final_exige_sustento_minimo_10_caracteres():
    with pytest.raises(ValidacionCnebError) as exc_corto:
        validar_situacion_final_manual("PRO", "Muy corto")
    assert exc_corto.value.estado_http == 422

    with pytest.raises(ValidacionCnebError):
        validar_situacion_final_manual("INVALIDO", "Sustento suficientemente largo para evaluación.")

    codigo_bd, sustento = validar_situacion_final_manual("RR", "Aprobado por acta de comité pedagógico extraordinario.")
    assert codigo_bd == "rr"
    assert len(sustento) >= 10


def test_excepciones_evaluacion_declaran_metadatos_problem_details():
    for err, codigo in (
        (PeriodoCerradoError("x"), 409),
        (ConflictoVersionError("x"), 409),
        (ValidacionCnebError("x"), 422),
        (RecursoEvaluacionNoEncontradoError("x"), 404),
    ):
        assert isinstance(err, EvaluacionError)
        assert err.estado_http == codigo
        assert err.titulo and err.tipo
