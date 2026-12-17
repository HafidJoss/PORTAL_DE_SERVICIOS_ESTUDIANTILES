"""Reglas de negocio puras para cuentas y roles por DNI (RF04, RF14, AC04)."""

import re
from datetime import datetime, timedelta, timezone

from .exceptions import (
    CuentaDuplicadaError,
    DatosCuentaInvalidosError,
    DatosVinculoInvalidosError,
    FichaEstudianteConflictoError,
    OperacionCuentaProtegidaError,
    VinculoConflictoError,
)

ROLES_PERMITIDOS: tuple[str, ...] = (
    "Administrador",
    "Dirección",
    "Secretaría Académica",
    "Docente",
    "Auxiliar",
    "Apoderado",
    "Estudiante",
)

_PATRON_DNI = re.compile(r"^\d{8}$")


def validar_datos_cuenta(
    *,
    nombre: str,
    dni: str,
    rol: str,
    dnis_existentes: list[str],
    permitir_admin: bool = False,
) -> tuple[str, str, str]:
    """Valida nombre completo, DNI de 8 dígitos único y rol permitido."""
    nombre_limpio = " ".join(nombre.strip().split())
    if len(nombre_limpio.split(" ")) < 2:
        raise DatosCuentaInvalidosError("Escribe nombres y apellidos completos.")

    dni_limpio = dni.strip()
    if not _PATRON_DNI.match(dni_limpio):
        raise DatosCuentaInvalidosError("El DNI debe tener exactamente 8 dígitos numéricos.")

    if rol not in ROLES_PERMITIDOS:
        raise DatosCuentaInvalidosError(f"El rol '{rol}' no es válido.")

    if rol == "Administrador" and not permitir_admin:
        raise DatosCuentaInvalidosError(
            "No se permite crear o escalar cuentas al rol Administrador desde este formulario."
        )

    if dni_limpio in set(dnis_existentes):
        raise CuentaDuplicadaError(f"Ya existe una cuenta registrada con el DNI {dni_limpio}.")

    return nombre_limpio, dni_limpio, rol


def validar_cuenta_modificable(rol_objetivo: str) -> None:
    """Protege cuentas de rol Administrador frente a edición, bloqueo o restablecimiento."""
    if rol_objetivo == "Administrador":
        raise OperacionCuentaProtegidaError(
            "No se puede editar, bloquear ni restablecer una cuenta con rol Administrador."
        )



# --- Permisos de gestión de cuentas (RF14) ---------------------------------------------------------

ROLES_GESTORES: frozenset[str] = frozenset({"Administrador", "Dirección", "Secretaría Académica"})
_RESERVADOS_A_DIRECCION: frozenset[str] = frozenset({"Administrador", "Dirección"})


def puede_gestionar_rol(actor: str, rol_objetivo: str) -> bool:
    """Administrador, Dirección y Secretaría gestionan cuentas; Secretaría no toca Administrador ni Dirección."""
    if actor not in ROLES_GESTORES:
        return False
    if actor == "Secretaría Académica" and rol_objetivo in _RESERVADOS_A_DIRECCION:
        return False
    return True


# --- Presentación de cuentas ---------------------------------------------------------------------

_ZONA_LIMA = timezone(timedelta(hours=-5), "America/Lima")  # Perú no usa horario de verano
_MESES = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")


def separar_nombre_completo(completo: str) -> tuple[str, str]:
    """Las dos últimas palabras son los apellidos; con dos palabras, una y una."""
    palabras = completo.split()
    if len(palabras) <= 2:
        return palabras[0], " ".join(palabras[1:])
    return " ".join(palabras[:-2]), " ".join(palabras[-2:])


def formatear_ultimo_acceso(momento: datetime | None, *, ahora: datetime) -> str:
    if momento is None:
        return "—"
    local, hoy = momento.astimezone(_ZONA_LIMA), ahora.astimezone(_ZONA_LIMA).date()
    if local.date() == hoy:
        return f"Hoy, {local:%H:%M}"
    if local.date() == hoy - timedelta(days=1):
        return f"Ayer, {local:%H:%M}"
    return f"{local.day} {_MESES[local.month - 1]}"


# --- Reglas de ficha de estudiante y vínculos apoderado-estudiante (RF04, RF21) ------------------

_ROLES_APODERADO = frozenset({"Apoderado", "apoderado"})
_ROLES_ESTUDIANTE = frozenset({"Estudiante", "estudiante"})


def validar_ficha(
    *,
    ficha_existente: str | None,
    codigo: str,
    codigo_ocupado_por_otro: bool,
) -> None:
    """Valida unicidad e inmutabilidad del código SIAGIE de la ficha del estudiante (RF21)."""
    if codigo_ocupado_por_otro:
        raise FichaEstudianteConflictoError(
            f"El código SIAGIE {codigo} ya pertenece a otro estudiante."
        )
    if ficha_existente is not None and ficha_existente != codigo:
        raise FichaEstudianteConflictoError(
            f"El estudiante ya tiene ficha registrada con el código SIAGIE {ficha_existente}."
        )


def validar_vinculo(
    *,
    rol_apoderado: str,
    rol_estudiante: str,
    tiene_ficha: bool,
    ya_vinculado: bool,
) -> None:
    """Verifica roles, existencia de ficha y unicidad antes de crear un vínculo (RF04)."""
    if rol_apoderado not in _ROLES_APODERADO:
        raise DatosVinculoInvalidosError("La cuenta seleccionada no tiene el rol Apoderado.")
    if rol_estudiante not in _ROLES_ESTUDIANTE:
        raise DatosVinculoInvalidosError("La cuenta destino no tiene el rol Estudiante.")
    if not tiene_ficha:
        raise VinculoConflictoError(
            "El estudiante aún no tiene ficha registrada. Primero registra su matrícula del año."
        )
    if ya_vinculado:
        raise VinculoConflictoError("El apoderado ya se encuentra vinculado con este estudiante.")
