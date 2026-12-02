"""Reglas puras de identidad: ingreso, intentos fallidos y activación (RF14, ADR-004)."""

import secrets
from datetime import datetime, timedelta

from .exceptions import (
    CodigoActivacionInvalidoError,
    ContrasenaInvalidaError,
    CredencialesInvalidasError,
    CuentaBloqueadaError,
    CuentaBloqueadaTemporalmenteError,
)

LONGITUD_MINIMA_CONTRASENA = 8


def bloqueo_vigente(bloqueado_hasta: datetime | None, ahora: datetime) -> bool:
    return bloqueado_hasta is not None and bloqueado_hasta > ahora


def evaluar_ingreso(
    *, estado: str, contrasena_correcta: bool, bloqueado_hasta: datetime | None, ahora: datetime
) -> None:
    """Decide si la cuenta puede ingresar; el orden evita revelar el estado sin la contraseña."""
    if bloqueo_vigente(bloqueado_hasta, ahora):
        raise CuentaBloqueadaTemporalmenteError()
    if not contrasena_correcta:
        raise CredencialesInvalidasError()
    if estado == "bloqueada":
        raise CuentaBloqueadaError()
    if estado != "activa":
        raise CredencialesInvalidasError()


def registrar_intento_fallido(
    intentos_actuales: int, *, ahora: datetime, maximo: int, minutos_bloqueo: int
) -> tuple[int, datetime | None]:
    """Devuelve (intentos, bloqueado_hasta): al llegar al máximo bloquea y reinicia el contador."""
    intentos = intentos_actuales + 1
    if intentos >= maximo:
        return 0, ahora + timedelta(minutes=minutos_bloqueo)
    return intentos, None


def validar_codigo_activacion(
    *, coincide: bool, usado_en: datetime | None, expira_en: datetime, ahora: datetime
) -> None:
    if not coincide or usado_en is not None or expira_en <= ahora:
        raise CodigoActivacionInvalidoError()


def validar_activacion(*, estado: str, acepta_privacidad: bool) -> None:
    if estado != "pendiente":
        raise CodigoActivacionInvalidoError("La cuenta no está pendiente de activación.")
    if not acepta_privacidad:
        raise CodigoActivacionInvalidoError("Debes aceptar el aviso de privacidad para activar tu cuenta.")


def validar_nueva_contrasena(contrasena: str) -> None:
    if len(contrasena) < LONGITUD_MINIMA_CONTRASENA:
        raise ContrasenaInvalidaError(
            f"La contraseña debe tener al menos {LONGITUD_MINIMA_CONTRASENA} caracteres."
        )


def enmascarar_documento(documento: str) -> str:
    if len(documento) <= 4:
        return "*" * len(documento)
    return documento[:2] + "*" * (len(documento) - 4) + documento[-2:]


_ALFABETO_CODIGO = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
LONGITUD_CODIGO = 6


def generar_codigo_activacion() -> str:
    """Código alfanumérico de 6 caracteres sin caracteres ambiguos (0/O, 1/I)."""
    return "".join(secrets.choice(_ALFABETO_CODIGO) for _ in range(LONGITUD_CODIGO))


def iniciales(nombres: str, apellidos: str) -> str:
    return (nombres[:1] + apellidos[:1]).upper()
