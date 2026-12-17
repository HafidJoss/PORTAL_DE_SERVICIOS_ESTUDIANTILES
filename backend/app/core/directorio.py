"""Directorio de personas por inversión de dependencia (ADR-008).

`identidad` y `core.pertenencia` necesitan nombres, hijos vinculados y estudiantes de un apoderado,
pero no pueden importar `personas` (que sí depende de `identidad`). `personas` implementa este
protocolo y `app.main` lo registra al crear la aplicación.
"""

import uuid
from dataclasses import dataclass, field
from typing import Protocol

from sqlalchemy.orm import Session


@dataclass(frozen=True)
class HijoPerfil:
    estudiante_id: uuid.UUID
    codigo: str
    nombres: str
    apellidos: str


@dataclass(frozen=True)
class PerfilPersona:
    persona_id: uuid.UUID
    nombres: str
    apellidos: str
    estudiante_id: uuid.UUID | None = None
    codigo_estudiante: str | None = None
    personal_id: uuid.UUID | None = None
    hijos: list[HijoPerfil] = field(default_factory=list)


@dataclass(frozen=True)
class PersonalActivo:
    """Miembro activo del personal institucional (docente, auxiliar, dirección, etc.)."""

    personal_id: uuid.UUID
    persona_id: uuid.UUID
    nombre_completo: str
    cargo: str
    documento: str = ""
    estado_cuenta: str = "activa"


@dataclass(frozen=True)
class ResumenCuentasDirectorio:
    """Conteo agregado de cuentas del portal por estado."""

    activas: int
    pendientes: int
    bloqueadas: int


class DirectorioPersonas(Protocol):
    def perfil_de_usuario(self, sesion: Session, usuario_id: uuid.UUID) -> PerfilPersona | None: ...

    def estudiantes_de_apoderado(self, sesion: Session, apoderado_id: uuid.UUID) -> set[uuid.UUID]: ...

    def listar_personal_activo(
        self, sesion: Session, cargos: tuple[str, ...] | None = None
    ) -> list[PersonalActivo]: ...

    def resumen_estados_cuentas(self, sesion: Session) -> ResumenCuentasDirectorio: ...


_directorio: DirectorioPersonas | None = None


def registrar_directorio(directorio: DirectorioPersonas) -> None:
    global _directorio
    _directorio = directorio


def obtener_directorio() -> DirectorioPersonas:
    if _directorio is None:
        raise RuntimeError("No hay un DirectorioPersonas registrado; app.main.crear_app lo registra.")
    return _directorio
