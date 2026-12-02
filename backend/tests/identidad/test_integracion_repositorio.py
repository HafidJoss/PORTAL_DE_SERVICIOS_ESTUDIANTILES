# Spec: identidad · Requirement: Bloqueo temporal por intentos fallidos de ingreso (RF14, ADR-004)
# Spec: identidad · Requirement: Activación persistente con código de un solo uso y aceptación del aviso (RF14, RF29)
"""Integración del repositorio de identidad con PostgreSQL 16 real."""

from datetime import UTC, date, datetime, timedelta

import pytest

from app.modules.identidad.repository import RepositorioIdentidadBD
from tests.fabricas import crear_aviso, crear_codigo, crear_cuenta

pytestmark = pytest.mark.integracion

AHORA = datetime(2026, 11, 20, 9, 0, tzinfo=UTC)


@pytest.fixture
def repositorio(sesion_bd) -> RepositorioIdentidadBD:
    return RepositorioIdentidadBD(sesion_bd)


def test_buscar_por_documento_y_obtener_varios(repositorio, sesion_bd):
    uno = crear_cuenta(sesion_bd, rol="docente", documento="41257836")
    dos = crear_cuenta(sesion_bd, rol="apoderado", documento="40871256")

    assert repositorio.buscar_por_documento("41257836").id == uno.usuario.id
    assert repositorio.buscar_por_documento("00000000") is None
    assert {u.id for u in repositorio.obtener_varios([uno.usuario.id, dos.usuario.id])} == {
        uno.usuario.id,
        dos.usuario.id,
    }


def test_incrementar_intentos_es_atomico_y_devuelve_el_total(repositorio, sesion_bd):
    cuenta = crear_cuenta(sesion_bd, rol="estudiante", documento="72458193")

    assert repositorio.incrementar_intentos(cuenta.usuario.id) == 1
    assert repositorio.incrementar_intentos(cuenta.usuario.id) == 2


def test_bloqueo_temporal_e_ingreso_reinician_el_contador(repositorio, sesion_bd):
    cuenta = crear_cuenta(sesion_bd, rol="estudiante", documento="72458193")
    repositorio.incrementar_intentos(cuenta.usuario.id)

    repositorio.bloquear_temporalmente(cuenta.usuario.id, AHORA + timedelta(minutes=15))
    usuario = repositorio.obtener(cuenta.usuario.id)
    assert usuario.intentosFallidos == 0
    assert usuario.bloqueadoHasta == AHORA + timedelta(minutes=15)

    repositorio.registrar_ingreso(cuenta.usuario.id, AHORA)
    usuario = repositorio.obtener(cuenta.usuario.id)
    assert usuario.bloqueadoHasta is None
    assert usuario.ultimoAcceso == AHORA


def test_incrementar_version_de_sesion(repositorio, sesion_bd):
    cuenta = crear_cuenta(sesion_bd, rol="estudiante", documento="72458193")

    assert repositorio.incrementar_version_sesion(cuenta.usuario.id) == 1
    assert repositorio.obtener(cuenta.usuario.id).versionSesion == 1


def test_crear_y_actualizar_usuario(repositorio):
    usuario = repositorio.crear_usuario("48123456", "apoderado")

    assert usuario.estado == "pendiente"
    repositorio.actualizar_datos(usuario.id, documento="48123457", rol="docente")
    repositorio.cambiar_estado(usuario.id, "bloqueada")
    actualizado = repositorio.obtener(usuario.id)
    assert (actualizado.documento, actualizado.rol, actualizado.estado) == ("48123457", "docente", "bloqueada")


def test_codigos_ultimo_sin_usar_invalidar_y_marcar_usado(repositorio, sesion_bd):
    cuenta = crear_cuenta(sesion_bd, rol="docente", documento="45876102", estado="pendiente", contrasena=None)
    crear_codigo(sesion_bd, cuenta.usuario, "AAAAAA", expira_en=AHORA + timedelta(hours=1))
    repositorio.crear_codigo(cuenta.usuario.id, "hash-nuevo", AHORA + timedelta(hours=72))

    ultimo = repositorio.ultimo_codigo_sin_usar(cuenta.usuario.id)
    assert ultimo.codigoHash == "hash-nuevo"

    repositorio.invalidar_codigos(cuenta.usuario.id, AHORA)
    assert repositorio.ultimo_codigo_sin_usar(cuenta.usuario.id).expiraEn == AHORA

    repositorio.marcar_codigo_usado(ultimo.id, AHORA)
    assert repositorio.ultimo_codigo_sin_usar(cuenta.usuario.id).codigoHash != "hash-nuevo"


def test_aviso_vigente_es_el_mas_reciente_ya_vigente(repositorio, sesion_bd):
    anterior = crear_aviso(sesion_bd, "2025.1")
    anterior.vigenteDesde = date(2025, 3, 1)
    vigente = crear_aviso(sesion_bd, "2026.1")
    futuro = crear_aviso(sesion_bd, "2027.1")
    futuro.vigenteDesde = date(2027, 1, 1)
    vigente.vigenteDesde = date(2026, 3, 1)
    sesion_bd.flush()

    assert repositorio.aviso_vigente(date(2026, 11, 20)).numeroVersion == "2026.1"


def test_registrar_aceptacion_del_aviso(repositorio, sesion_bd):
    cuenta = crear_cuenta(sesion_bd, rol="estudiante", documento="72458193")
    aviso = crear_aviso(sesion_bd)

    repositorio.registrar_aceptacion_aviso(cuenta.usuario.id, aviso.id, AHORA)

    usuario = repositorio.obtener(cuenta.usuario.id)
    assert usuario.avisoAceptadoId == aviso.id
    assert usuario.avisoAceptadoEn == AHORA
