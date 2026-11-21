"""Roles del portal (RF14): etiqueta del contrato OpenAPI ↔ valor físico de enumRol (ADR-010)."""

_ETIQUETA_POR_ROL: dict[str, str] = {
    "administrador": "Administrador",
    "direccion": "Dirección",
    "secretariaAcademica": "Secretaría Académica",
    "docente": "Docente",
    "auxiliar": "Auxiliar",
    "apoderado": "Apoderado",
    "estudiante": "Estudiante",
}
_ROL_POR_ETIQUETA = {etiqueta: rol for rol, etiqueta in _ETIQUETA_POR_ROL.items()}

ROLES: tuple[str, ...] = tuple(_ETIQUETA_POR_ROL)
ROLES_PERSONAL: frozenset[str] = frozenset({"administrador", "direccion", "secretariaAcademica", "docente", "auxiliar"})


def etiqueta_rol(rol: str) -> str:
    try:
        return _ETIQUETA_POR_ROL[rol]
    except KeyError as error:
        raise ValueError(f"Rol desconocido: {rol}") from error


def valor_rol(etiqueta: str) -> str:
    try:
        return _ROL_POR_ETIQUETA[etiqueta]
    except KeyError as error:
        raise ValueError(f"Rol desconocido: {etiqueta}") from error
