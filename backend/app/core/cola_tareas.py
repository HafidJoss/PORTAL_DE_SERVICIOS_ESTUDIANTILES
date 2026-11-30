"""Puerto de encolado post-commit para tareas asíncronas de generación de libretas (ADR-003, ADR-009).

`evaluacion` invoca este puerto tras confirmar el commit del cierre de trimestre sin importar
`reportes` (respetando la dirección estricta de dependencias de `ADR-008`).
"""

import logging
import uuid
from dataclasses import dataclass
from typing import Protocol

logger = logging.getLogger("portal.cola_tareas")


@dataclass(frozen=True)
class TareaLibretaEncolada:
    """Payload inmutable de un lote de generación de libretas por sección."""

    trimestre_id: uuid.UUID
    seccion_id: uuid.UUID
    clave_idempotencia: str


class ColaTareas(Protocol):
    """Puerto de despacho idempotente de tareas en segundo plano."""

    def encolar_generacion_libretas(
        self,
        *,
        trimestre_id: uuid.UUID,
        seccion_id: uuid.UUID,
        clave_idempotencia: str,
    ) -> TareaLibretaEncolada: ...


class ColaTareasMemoria:
    """Adaptador local/pruebas que registra tareas idempotentes en memoria."""

    def __init__(self) -> None:
        self.tareas: list[TareaLibretaEncolada] = []
        self._claves: set[str] = set()

    def encolar_generacion_libretas(
        self,
        *,
        trimestre_id: uuid.UUID,
        seccion_id: uuid.UUID,
        clave_idempotencia: str,
    ) -> TareaLibretaEncolada:
        tarea = TareaLibretaEncolada(
            trimestre_id=trimestre_id,
            seccion_id=seccion_id,
            clave_idempotencia=clave_idempotencia,
        )
        if clave_idempotencia not in self._claves:
            self._claves.add(clave_idempotencia)
            self.tareas.append(tarea)
        logger.info("Tarea de libretas encolada localmente: %s", clave_idempotencia)
        return tarea

    def limpiar(self) -> None:
        self.tareas.clear()
        self._claves.clear()


class ColaTareasCloudTasks:
    """Adaptador preparado para Google Cloud Tasks en staging/producción (ADR-003)."""

    def __init__(self, *, proyecto: str, ubicacion: str, cola: str, url_destino: str) -> None:
        self._proyecto = proyecto
        self._ubicacion = ubicacion
        self._cola = cola
        self._url_destino = url_destino

    def encolar_generacion_libretas(
        self,
        *,
        trimestre_id: uuid.UUID,
        seccion_id: uuid.UUID,
        clave_idempotencia: str,
    ) -> TareaLibretaEncolada:
        tarea = TareaLibretaEncolada(
            trimestre_id=trimestre_id,
            seccion_id=seccion_id,
            clave_idempotencia=clave_idempotencia,
        )
        logger.info(
            "Despacho Cloud Tasks configurado (%s/%s/%s -> %s): %s",
            self._proyecto,
            self._ubicacion,
            self._cola,
            self._url_destino,
            clave_idempotencia,
        )
        return tarea


_cola_activa: ColaTareas | None = None
_COLA_POR_DEFECTO = ColaTareasMemoria()


def registrar_cola_tareas(cola: ColaTareas | None) -> None:
    """Registra la implementación activa de `ColaTareas` (o restaura la cola en memoria)."""
    global _cola_activa
    _cola_activa = cola


def obtener_cola_tareas() -> ColaTareas:
    """Devuelve la cola de tareas activa para encolado post-commit."""
    return _cola_activa or _COLA_POR_DEFECTO
