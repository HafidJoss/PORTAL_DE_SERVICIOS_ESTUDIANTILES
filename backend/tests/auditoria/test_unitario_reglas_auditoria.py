# Spec: auditoria · Requirement: Consulta filtrable de la bitácora inalterable y exportación CSV (RF18, RF29, AC04, ADR-005)  # noqa: E501
"""Pruebas unitarias de reglas puras del módulo de auditoría."""

import json
from datetime import UTC, datetime

import pytest

from app.modules.auditoria.exceptions import (
    AuditoriaError,
    FiltroAuditoriaInvalidoError,
    PermisoAuditoriaDenegadoError,
)
from app.modules.auditoria.reglas import (
    TIPOS_EVENTO_AUDITORIA,
    construir_csv_bitacora,
    desempaquetar_valor_jsonb,
    empaquetar_valor_jsonb,
    escapar_celda_csv,
    formatear_fecha_hora_lima,
    normalizar_ip_para_inet,
    validar_filtro_tipo,
)
from app.modules.auditoria.schemas import EventoAuditoriaOut


def test_excepciones_auditoria_exponen_codigos_http_esperados():
    filtro_err = FiltroAuditoriaInvalidoError("Filtro inválido")
    permiso_err = PermisoAuditoriaDenegadoError("Sin permiso")

    assert isinstance(filtro_err, AuditoriaError)
    assert filtro_err.estado_http == 422
    assert isinstance(permiso_err, AuditoriaError)
    assert permiso_err.estado_http == 403


def test_validar_filtro_tipo_acepta_catalogo_y_rechaza_desconocidos():
    assert TIPOS_EVENTO_AUDITORIA == (
        "Todos",
        "Calificativo",
        "Nivel",
        "Estado",
        "Libreta",
        "Reapertura",
        "Cuenta",
        "Asignación",
        "Seguridad",
        "Sesión",
    )
    for tipo in TIPOS_EVENTO_AUDITORIA:
        assert validar_filtro_tipo(f"  {tipo} ") == tipo

    for invalido in ("", "   ", "Invalido", "cuenta", "Otro"):
        with pytest.raises(FiltroAuditoriaInvalidoError):
            validar_filtro_tipo(invalido)


@pytest.mark.parametrize(
    ("entrada", "esperado"),
    [
        ("181.65.22.14", "181.65.22.14"),
        (" 190.42.118.7 ", "190.42.118.7"),
        ("2001:0db8:0000:0000:0000:0000:0000:0001", "2001:db8::1"),
        (None, None),
        ("", None),
        ("   ", None),
        ("desconocida", None),
        ("testclient", None),
        ("no-es-ip", None),
        ("999.999.999.999", None),
    ],
)
def test_normalizar_ip_para_inet(entrada, esperado):
    assert normalizar_ip_para_inet(entrada) == esperado


def test_formatear_fecha_hora_lima_convierte_a_america_lima_y_usa_meses_cortos():
    fecha, hora = formatear_fecha_hora_lima(datetime(2026, 11, 12, 12, 58, 12, tzinfo=UTC))
    assert (fecha, hora) == ("12 nov 2026", "07:58:12")

    # Cambio de día al restar 5 horas
    fecha_anterior, hora_anterior = formatear_fecha_hora_lima(datetime(2026, 9, 5, 2, 30, 44, tzinfo=UTC))
    assert (fecha_anterior, hora_anterior) == ("4 sep 2026", "21:30:44")

    meses_esperados = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
    meses_obtenidos = [
        formatear_fecha_hora_lima(datetime(2026, mes, 15, 17, 0, 0, tzinfo=UTC))[0].split()[1]
        for mes in range(1, 13)
    ]
    assert meses_obtenidos == meses_esperados


def test_empaquetar_y_desempaquetar_valor_jsonb():
    assert empaquetar_valor_jsonb(None) is None
    assert empaquetar_valor_jsonb("Creada") == {"texto": "Creada"}
    assert empaquetar_valor_jsonb("") == {"texto": ""}

    assert desempaquetar_valor_jsonb(None) == "—"
    assert desempaquetar_valor_jsonb({"texto": "Activa"}) == "Activa"
    payload = {"estado": "cerrado", "nota": 18}
    assert desempaquetar_valor_jsonb(payload) == json.dumps(payload, ensure_ascii=False)


def test_escapar_celda_csv_y_construir_csv_bitacora():
    assert escapar_celda_csv('Dijo "hola"; adiós') == '"Dijo ""hola""; adiós"'

    vacio = construir_csv_bitacora([])
    assert vacio == '\ufeff"Fecha";"Hora";"Usuario";"Rol";"Evento";"Entidad";"Antes";"Después";"IP"'

    evento = EventoAuditoriaOut(
        id="e1",
        fecha="12 nov 2026",
        hora="07:58:12",
        usuario="Marco Ayala",
        rol="Administrador",
        tipo="Cuenta",
        entidad='Cuenta de "Ana"; Prueba',
        antes="—",
        despues="Creada",
        ip="181.65.22.14",
    )
    csv_texto = construir_csv_bitacora([evento])
    assert csv_texto.startswith("\ufeff")
    lineas = csv_texto.lstrip("\ufeff").split("\r\n")
    assert len(lineas) == 2
    assert lineas[0] == '"Fecha";"Hora";"Usuario";"Rol";"Evento";"Entidad";"Antes";"Después";"IP"'
    assert (
        lineas[1]
        == '"12 nov 2026";"07:58:12";"Marco Ayala";"Administrador";"Cuenta";'
        '"Cuenta de ""Ana""; Prueba";"—";"Creada";"181.65.22.14"'
    )
