"""Protocolos transversales de ocupación de secciones y contexto escolar (ADR-008).

`institucion` necesita contar estudiantes asignados antes de eliminar una sección (`RF03`),
pero no puede importar `matriculas` (Nivel 3) porque `matriculas` ya depende de `institucion` (Nivel 4).
`identidad` y `personas` (Nivel 4) necesitan `grado_seccion`, `tutor` y `secciones_a_cargo`.
`matriculas` implementa estos protocolos y `app.main` los registra al iniciar.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from sqlalchemy.orm import Session


@dataclass(frozen=True)
class ContextoEstudiante:
    """Resumen de ubicación escolar de un estudiante en el año vigente."""

    grado_seccion: str
    tutor: str
    seccion_id: uuid.UUID | None = None
    estado_matricula: str = "activo"
    fecha_cambio_estado: datetime | None = None


class OcupacionSecciones(Protocol):
    """Consulta la cantidad de estudiantes asignados a una o varias secciones."""

    def contar_en_seccion(self, sesion: Session, seccion_id: uuid.UUID) -> int: ...

    def contar_por_secciones(self, sesion: Session, seccion_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]: ...


class ContextoEscolar(Protocol):
    """Resuelve grado/sección/tutor de estudiantes y secciones a cargo de docentes."""

    def contexto_estudiantes(
        self, sesion: Session, estudiante_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, ContextoEstudiante]: ...

    def secciones_de_docente(self, sesion: Session, personal_id: uuid.UUID) -> list[str]: ...


class _OcupacionVacia:
    def contar_en_seccion(self, sesion: Session, seccion_id: uuid.UUID) -> int:
        return 0

    def contar_por_secciones(self, sesion: Session, seccion_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
        return {}


class _ContextoEscolarVacio:
    def contexto_estudiantes(
        self, sesion: Session, estudiante_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, ContextoEstudiante]:
        return {}

    def secciones_de_docente(self, sesion: Session, personal_id: uuid.UUID) -> list[str]:
        return []


_ocupacion: OcupacionSecciones | None = None
_contexto: ContextoEscolar | None = None
_OCUPACION_POR_DEFECTO = _OcupacionVacia()
_CONTEXTO_POR_DEFECTO = _ContextoEscolarVacio()


def registrar_ocupacion(ocupacion: OcupacionSecciones | None) -> None:
    """Registra la implementación productiva de `OcupacionSecciones` (o limpia en pruebas)."""
    global _ocupacion
    _ocupacion = ocupacion


def obtener_ocupacion() -> OcupacionSecciones:
    """Devuelve la implementación activa o un respaldo neutro para pruebas aisladas."""
    return _ocupacion or _OCUPACION_POR_DEFECTO


def registrar_contexto_escolar(contexto: ContextoEscolar | None) -> None:
    """Registra la implementación productiva de `ContextoEscolar` (o limpia en pruebas)."""
    global _contexto
    _contexto = contexto


def obtener_contexto_escolar() -> ContextoEscolar:
    """Devuelve la implementación activa o un respaldo neutro para pruebas aisladas."""
    return _contexto or _CONTEXTO_POR_DEFECTO
