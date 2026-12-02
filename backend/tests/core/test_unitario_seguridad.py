# Spec: identidad · Requirement: Renovación, vencimiento e invalidación de la sesión (RF14, ADR-004)
"""Pruebas unitarias de las primitivas de seguridad: argon2, JWT y renovación de la sesión."""

from datetime import UTC, datetime, timedelta

import pytest

from app.core.seguridad import (
    TokenInvalidoError,
    debe_renovarse,
    decodificar_token,
    emitir_token,
    generar_csrf,
    hashear_contrasena,
    nueva_expiracion,
    verificar_contrasena,
)

SECRETO = "secreto-de-pruebas-con-longitud-suficiente-1234"
INICIO = datetime(2026, 11, 20, 8, 0, tzinfo=UTC)


def _emitir(ahora: datetime = INICIO, inicio: datetime = INICIO, version: int = 3) -> tuple[str, datetime]:
    return emitir_token(
        usuario_id="7c9e6679-7425-40de-944b-e07fc1f90ae7",
        version_sesion=version,
        inicio=inicio,
        csrf="csrf-123",
        ahora=ahora,
        secreto=SECRETO,
        minutos=30,
        horas_maximas=8,
    )


def test_hash_de_contrasena_verifica_solo_la_clave_correcta():
    hash_guardado = hashear_contrasena("Portal2026!")

    assert hash_guardado.startswith("$argon2")
    assert verificar_contrasena(hash_guardado, "Portal2026!")
    assert not verificar_contrasena(hash_guardado, "otra-clave")


def test_verificar_contrasena_con_hash_nulo_o_corrupto_devuelve_falso():
    assert not verificar_contrasena(None, "Portal2026!")
    assert not verificar_contrasena("no-es-un-hash", "Portal2026!")


def test_generar_csrf_es_aleatorio_y_largo():
    primero, segundo = generar_csrf(), generar_csrf()

    assert primero != segundo
    assert len(primero) >= 32


def test_token_emitido_se_decodifica_con_sus_datos():
    token, expira = _emitir()

    datos = decodificar_token(token, secreto=SECRETO, ahora=INICIO + timedelta(minutes=5))

    assert datos.usuario_id == "7c9e6679-7425-40de-944b-e07fc1f90ae7"
    assert datos.version_sesion == 3
    assert datos.inicio == INICIO
    assert datos.csrf == "csrf-123"
    assert datos.expira == expira == INICIO + timedelta(minutes=30)


def test_token_vencido_es_invalido():
    token, _ = _emitir()

    with pytest.raises(TokenInvalidoError):
        decodificar_token(token, secreto=SECRETO, ahora=INICIO + timedelta(minutes=31))


def test_token_alterado_o_con_otro_secreto_es_invalido():
    token, _ = _emitir()

    with pytest.raises(TokenInvalidoError):
        decodificar_token(token + "x", secreto=SECRETO, ahora=INICIO)
    with pytest.raises(TokenInvalidoError):
        decodificar_token(token, secreto="otro-secreto-distinto-con-longitud-suficiente", ahora=INICIO)


def test_nueva_expiracion_no_supera_el_maximo_de_8_horas():
    ahora = INICIO + timedelta(hours=7, minutes=50)

    assert nueva_expiracion(inicio=INICIO, ahora=INICIO, minutos=30, horas_maximas=8) == INICIO + timedelta(minutes=30)
    assert nueva_expiracion(inicio=INICIO, ahora=ahora, minutos=30, horas_maximas=8) == INICIO + timedelta(hours=8)


def test_debe_renovarse_solo_cerca_del_vencimiento_y_dentro_del_maximo():
    token, _ = _emitir(ahora=INICIO + timedelta(hours=2), inicio=INICIO)
    datos = decodificar_token(token, secreto=SECRETO, ahora=INICIO + timedelta(hours=2))

    assert not debe_renovarse(
        datos, ahora=INICIO + timedelta(hours=2, minutes=5), minutos_renovacion=15, horas_maximas=8
    )
    assert debe_renovarse(datos, ahora=INICIO + timedelta(hours=2, minutes=20), minutos_renovacion=15, horas_maximas=8)


def test_no_renueva_cuando_ya_alcanzo_el_maximo_de_sesion():
    ahora_emision = INICIO + timedelta(hours=7, minutes=50)
    token, expira = _emitir(ahora=ahora_emision, inicio=INICIO)
    datos = decodificar_token(token, secreto=SECRETO, ahora=ahora_emision)

    assert expira == INICIO + timedelta(hours=8)
    assert not debe_renovarse(datos, ahora=ahora_emision + timedelta(minutes=5), minutos_renovacion=15, horas_maximas=8)
