"""Reglas de negocio puras para asignación, movimiento de nómina escolar y permisos (RF21, HU13, AC04)."""

from .exceptions import (
    AsignacionGradoIncompatibleError,
    MovimientoSeccionInvalidoError,
    PermisoMatriculaDenegadoError,
)

SECCION_POOL_ID = "__pool"
ROLES_GESTION_MATRICULAS: frozenset[str] = frozenset({"administrador", "secretariaAcademica"})

_ESTADO_UI_A_BD: dict[str, str] = {
    "Activo": "activo",
    "Retirado": "retirado",
    "Trasladado": "trasladado",
}
_ESTADO_BD_A_UI: dict[str, str] = {bd: etiqueta for etiqueta, bd in _ESTADO_UI_A_BD.items()}


def estado_matricula_a_bd(estado_ui: str) -> str:
    """Convierte la etiqueta UI del estado de matrícula al valor físico de `enumEstadoMatricula`."""
    try:
        return _ESTADO_UI_A_BD[estado_ui]
    except KeyError as error:
        raise ValueError(f"Estado de matrícula inválido: '{estado_ui}'.") from error


def estado_bd_a_matricula(estado_bd: str) -> str:
    """Convierte el valor físico de `enumEstadoMatricula` en PostgreSQL a su etiqueta UI."""
    try:
        return _ESTADO_BD_A_UI[estado_bd]
    except KeyError as error:
        raise ValueError(f"Estado de matrícula en BD inválido: '{estado_bd}'.") from error


def validar_es_retiro_al_pool(seccion_destino_id: str) -> bool:
    """Indica si el identificador de destino corresponde al retiro hacia el pool sin sección."""
    return seccion_destino_id == SECCION_POOL_ID


def validar_permiso_matriculas(rol: str) -> None:
    """Verifica que el rol esté autorizado para consultar o modificar matrículas (RF21, AC04)."""
    if rol not in ROLES_GESTION_MATRICULAS:
        raise PermisoMatriculaDenegadoError(
            "Solo Administrador o Secretaría Académica pueden gestionar matrículas."
        )


def validar_asignacion_desde_pool(
    *,
    nivel_estudiante: str,
    grado_estudiante: int,
    nivel_seccion: str,
    grado_seccion: int,
) -> None:
    """Verifica que el estudiante sin sección corresponda al mismo nivel y grado de la sección."""
    if nivel_estudiante != nivel_seccion:
        raise AsignacionGradoIncompatibleError(
            f"El estudiante pertenece al nivel {nivel_estudiante}, no a {nivel_seccion}."
        )
    if grado_estudiante != grado_seccion:
        raise AsignacionGradoIncompatibleError(
            f"El estudiante corresponde a {grado_estudiante}.° grado y no puede asignarse a {grado_seccion}.° grado."
        )


def validar_movimiento_seccion(
    *,
    seccion_origen_id: str,
    seccion_destino_id: str,
    nivel_origen: str,
    grado_origen: int,
    nivel_destino: str,
    grado_destino: int,
) -> None:
    """Verifica que el traslado interno sea a una sección distinta del mismo nivel y grado."""
    if seccion_origen_id == seccion_destino_id:
        raise MovimientoSeccionInvalidoError(
            "El estudiante ya pertenece a la misma sección de destino."
        )
    if nivel_origen != nivel_destino or grado_origen != grado_destino:
        raise MovimientoSeccionInvalidoError(
            "Solo se puede mover a un estudiante a otra sección del mismo nivel y grado."
        )
