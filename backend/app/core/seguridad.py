"""Primitivas de seguridad puras: hash argon2, JWT de sesión y renovación (ADR-004).

No dependen de FastAPI ni de la base de datos.
"""

import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

_HASHER = PasswordHasher()
_ALGORITMO = "HS256"


class TokenInvalidoError(Exception):
    """El token falta, está alterado, firmado con otro secreto o vencido."""


@dataclass(frozen=True)
class DatosToken:
    usuario_id: str
    version_sesion: int
    inicio: datetime
    csrf: str
    expira: datetime


def hashear_contrasena(contrasena: str) -> str:
    return _HASHER.hash(contrasena)


def verificar_contrasena(hash_guardado: str | None, contrasena: str) -> bool:
    if not hash_guardado:
        return False
    try:
        return _HASHER.verify(hash_guardado, contrasena)
    except (VerificationError, InvalidHashError):
        return False


_HASH_FICTICIO = hashear_contrasena(secrets.token_urlsafe(16))


def verificar_contra_hash_ficticio(contrasena: str) -> None:
    """Iguala el tiempo de respuesta cuando el DNI no existe: no revela si la cuenta existe."""
    verificar_contrasena(_HASH_FICTICIO, contrasena)


def generar_csrf() -> str:
    return secrets.token_urlsafe(32)


def nueva_expiracion(*, inicio: datetime, ahora: datetime, minutos: int, horas_maximas: int) -> datetime:
    return min(ahora + timedelta(minutes=minutos), inicio + timedelta(hours=horas_maximas))


def emitir_token(
    *,
    usuario_id: str,
    version_sesion: int,
    inicio: datetime,
    csrf: str,
    ahora: datetime,
    secreto: str,
    minutos: int,
    horas_maximas: int,
) -> tuple[str, datetime]:
    expira = nueva_expiracion(inicio=inicio, ahora=ahora, minutos=minutos, horas_maximas=horas_maximas)
    carga = {
        "sub": usuario_id,
        "ver": version_sesion,
        "ini": int(inicio.timestamp()),
        "csrf": csrf,
        "exp": int(expira.timestamp()),
    }
    return jwt.encode(carga, secreto, algorithm=_ALGORITMO), expira


def decodificar_token(token: str, *, secreto: str, ahora: datetime) -> DatosToken:
    """Valida firma y estructura; el vencimiento se compara con `ahora` para ser determinista."""
    try:
        carga = jwt.decode(
            token,
            secreto,
            algorithms=[_ALGORITMO],
            options={"verify_exp": False, "require": ["sub", "ver", "ini", "csrf", "exp"]},
        )
    except jwt.PyJWTError as error:
        raise TokenInvalidoError(str(error)) from error

    zona = ahora.tzinfo
    expira = datetime.fromtimestamp(carga["exp"], tz=zona)
    if ahora >= expira:
        raise TokenInvalidoError("El token venció.")
    return DatosToken(
        usuario_id=str(carga["sub"]),
        version_sesion=int(carga["ver"]),
        inicio=datetime.fromtimestamp(carga["ini"], tz=zona),
        csrf=str(carga["csrf"]),
        expira=expira,
    )


def debe_renovarse(datos: DatosToken, *, ahora: datetime, minutos_renovacion: int, horas_maximas: int) -> bool:
    """Renueva cuando falta poco para vencer y aún queda margen antes del máximo de sesión."""
    cerca_de_vencer = datos.expira - ahora < timedelta(minutes=minutos_renovacion)
    queda_margen = datos.inicio + timedelta(hours=horas_maximas) > datos.expira
    return cerca_de_vencer and queda_margen
