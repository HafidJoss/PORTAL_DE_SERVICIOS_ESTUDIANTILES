# Spec: identidad · Requirement: Bloqueo temporal por intentos fallidos de ingreso (RF14, ADR-004)
# Spec: identidad · Requirement: Activación persistente con código de un solo uso y aceptación del aviso (RF14, RF29)
"""Pruebas unitarias de las reglas puras de identidad."""

from datetime import UTC, datetime, timedelta

import pytest

from app.modules.identidad import reglas
from app.modules.identidad.exceptions import (
    CodigoActivacionInvalidoError,
    ContrasenaInvalidaError,
    CredencialesInvalidasError,
    CuentaBloqueadaError,
    CuentaBloqueadaTemporalmenteError,
)

AHORA = datetime(2026, 11, 20, 9, 0, tzinfo=UTC)


def test_ingreso_permitido_con_cuenta_activa_y_contrasena_correcta():
    reglas.evaluar_ingreso(estado="activa", contrasena_correcta=True, bloqueado_hasta=None, ahora=AHORA)


def test_contrasena_incorrecta_responde_credenciales_invalidas():
    with pytest.raises(CredencialesInvalidasError):
        reglas.evaluar_ingreso(estado="activa", contrasena_correcta=False, bloqueado_hasta=None, ahora=AHORA)


def test_cuenta_pendiente_sin_contrasena_responde_credenciales_invalidas():
    with pytest.raises(CredencialesInvalidasError):
        reglas.evaluar_ingreso(estado="pendiente", contrasena_correcta=False, bloqueado_hasta=None, ahora=AHORA)


def test_cuenta_bloqueada_por_administrador_con_contrasena_correcta():
    with pytest.raises(CuentaBloqueadaError):
        reglas.evaluar_ingreso(estado="bloqueada", contrasena_correcta=True, bloqueado_hasta=None, ahora=AHORA)


def test_bloqueo_temporal_vigente_tiene_prioridad_aunque_la_contrasena_sea_correcta():
    with pytest.raises(CuentaBloqueadaTemporalmenteError):
        reglas.evaluar_ingreso(
            estado="activa", contrasena_correcta=True, bloqueado_hasta=AHORA + timedelta(minutes=1), ahora=AHORA
        )


def test_bloqueo_temporal_vencido_ya_no_impide_ingresar():
    reglas.evaluar_ingreso(
        estado="activa", contrasena_correcta=True, bloqueado_hasta=AHORA - timedelta(seconds=1), ahora=AHORA
    )


def test_intentos_fallidos_acumulan_hasta_el_maximo():
    assert reglas.registrar_intento_fallido(3, ahora=AHORA, maximo=5, minutos_bloqueo=15) == (4, None)


def test_quinto_intento_fallido_bloquea_15_minutos_y_reinicia_el_contador():
    assert reglas.registrar_intento_fallido(4, ahora=AHORA, maximo=5, minutos_bloqueo=15) == (
        0,
        AHORA + timedelta(minutes=15),
    )


def test_codigo_vigente_sin_usar_y_coincidente_es_valido():
    reglas.validar_codigo_activacion(coincide=True, usado_en=None, expira_en=AHORA + timedelta(hours=1), ahora=AHORA)


@pytest.mark.parametrize(
    ("coincide", "usado_en", "expira_en"),
    [
        (False, None, AHORA + timedelta(hours=1)),
        (True, AHORA - timedelta(hours=1), AHORA + timedelta(hours=1)),
        (True, None, AHORA - timedelta(seconds=1)),
    ],
)
def test_codigo_incorrecto_usado_o_vencido_es_invalido(coincide, usado_en, expira_en):
    with pytest.raises(CodigoActivacionInvalidoError):
        reglas.validar_codigo_activacion(coincide=coincide, usado_en=usado_en, expira_en=expira_en, ahora=AHORA)


def test_activacion_exige_cuenta_pendiente_y_aceptar_el_aviso():
    reglas.validar_activacion(estado="pendiente", acepta_privacidad=True)
    with pytest.raises(CodigoActivacionInvalidoError):
        reglas.validar_activacion(estado="activa", acepta_privacidad=True)
    with pytest.raises(CodigoActivacionInvalidoError):
        reglas.validar_activacion(estado="pendiente", acepta_privacidad=False)


def test_nueva_contrasena_debe_tener_al_menos_8_caracteres():
    reglas.validar_nueva_contrasena("12345678")
    with pytest.raises(ContrasenaInvalidaError):
        reglas.validar_nueva_contrasena("1234567")


def test_enmascarar_documento_oculta_los_digitos_centrales():
    assert reglas.enmascarar_documento("72458193") == "72****93"


def test_genera_codigo_activacion_de_6_caracteres_sin_ambiguos():
    codigo = reglas.generar_codigo_activacion()

    assert len(codigo) == 6
    assert all(caracter not in "0O1I" for caracter in codigo)


def test_iniciales_de_nombres_y_apellidos():
    assert reglas.iniciales("Luis Ángel", "Quispe Huamán") == "LQ"
