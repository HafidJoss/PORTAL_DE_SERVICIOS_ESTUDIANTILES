# Spec: seguimiento · Requirement: Composición real de seguimiento multi-hijo, cursor en novedades y última visita (RF01, RF26, DA05, ADR-006)  # noqa: E501
# Spec: seguimiento · Requirement: Avance de calificaciones, asistencia y pendientes por sección (RF31, HU17, AC04)
"""Pruebas unitarias puras de reglas y excepciones del módulo de seguimiento (sin BD)."""

from datetime import UTC, datetime

import pytest

from app.modules.seguimiento.exceptions import (
    CursoNoEncontradoError,
    CursorInvalidoError,
    SeccionSinAlcanceError,
    SeguimientoError,
)
from app.modules.seguimiento.reglas import (
    ItemOrdenable,
    agregar_avance_seccion,
    codificar_cursor,
    contar_novedades_sin_ver,
    decodificar_cursor,
    paginar_por_cursor,
)


def test_codificar_y_decodificar_cursor_y_rechazar_invalido():
    fecha = datetime(2026, 11, 12, 14, 30, tzinfo=UTC)
    cursor = codificar_cursor(fecha, "nov-01")
    fecha_dec, id_dec = decodificar_cursor(cursor)
    assert fecha_dec == fecha
    assert id_dec == "nov-01"

    with pytest.raises(CursorInvalidoError) as exc:
        decodificar_cursor("!!!no-es-base64-valido!!!")
    assert exc.value.estado_http == 422


def test_paginacion_por_cursor_no_duplica_ni_omite_elementos():
    items = [
        ItemOrdenable(id=f"n-{i}", fecha=datetime(2026, 11, 10 + i, 10, 0, tzinfo=UTC), payload=i)
        for i in range(5)
    ]
    pagina1, cursor1 = paginar_por_cursor(items, cursor=None, limite=2)
    assert [it.id for it in pagina1] == ["n-4", "n-3"]
    assert cursor1 is not None

    pagina2, cursor2 = paginar_por_cursor(items, cursor=cursor1, limite=2)
    assert [it.id for it in pagina2] == ["n-2", "n-1"]
    assert cursor2 is not None

    pagina3, cursor3 = paginar_por_cursor(items, cursor=cursor2, limite=2)
    assert [it.id for it in pagina3] == ["n-0"]
    assert cursor3 is None


def test_contar_novedades_sin_ver_solo_cuenta_posteriores_a_ultima_visita():
    visita = datetime(2026, 11, 11, 12, 0, tzinfo=UTC)
    fechas = [
        datetime(2026, 11, 10, 12, 0, tzinfo=UTC),
        datetime(2026, 11, 11, 12, 0, tzinfo=UTC),
        datetime(2026, 11, 12, 9, 0, tzinfo=UTC),
        datetime(2026, 11, 13, 9, 0, tzinfo=UTC),
    ]
    assert contar_novedades_sin_ver(fechas, ultima_visita=visita) == 2
    assert contar_novedades_sin_ver(fechas, ultima_visita=None) == 4


def test_agregar_avance_seccion_calcula_porcentajes_sin_division_por_cero():
    metricas = agregar_avance_seccion(
        competencias_confirmadas=3,
        competencias_total=4,
        asistencias_presentes=18,
        asistencias_totales=20,
        pendientes_actividades=5,
    )
    assert metricas["porcentaje_avance_cierre"] == 75
    assert metricas["porcentaje_asistencia"] == 90
    assert metricas["pendientes_total"] == 5

    vacio = agregar_avance_seccion(
        competencias_confirmadas=0,
        competencias_total=0,
        asistencias_presentes=0,
        asistencias_totales=0,
        pendientes_actividades=0,
    )
    assert vacio["porcentaje_avance_cierre"] == 0
    assert vacio["porcentaje_asistencia"] == 100


def test_excepciones_seguimiento_declaran_metadatos_problem_details():
    for err, codigo in (
        (SeccionSinAlcanceError("x"), 403),
        (CursoNoEncontradoError("x"), 404),
        (CursorInvalidoError("x"), 422),
    ):
        assert isinstance(err, SeguimientoError)
        assert err.estado_http == codigo
        assert err.titulo and err.tipo
