"""Despacho asíncrono idempotente de tareas y verificación OIDC para workers internos (ADR-003, ADR-009)."""

import hmac
import json
import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

from .config import Configuracion, obtener_configuracion

logger = logging.getLogger("portal.tareas")


class ErrorAutenticacionTarea(Exception):
    """El token Bearer/OIDC del worker interno es inválido o no autorizado."""


@dataclass(frozen=True)
class TareaDespachada:
    """Representación inmutable de una tarea encolada con clave de idempotencia."""

    tipo: str
    ruta_destino: str
    clave_idempotencia: str
    payload: dict[str, Any]


class EncoladorTareas(Protocol):
    """Puerto para encolar lotes de libretas y exportaciones post-commit."""

    def encolar_lote_libretas(
        self,
        *,
        trimestre_id: uuid.UUID,
        seccion_id: uuid.UUID,
        clave_idempotencia: str,
    ) -> TareaDespachada: ...

    def encolar_exportacion(
        self,
        *,
        exportacion_id: uuid.UUID,
        clave_idempotencia: str,
    ) -> TareaDespachada: ...


class EncoladorLocal:
    """Adaptador en memoria para desarrollo y pruebas deterministas con deduplicación por clave."""

    def __init__(self) -> None:
        self.pendientes: list[TareaDespachada] = []
        self._claves: set[str] = set()

    def _registrar(self, tarea: TareaDespachada) -> TareaDespachada:
        if tarea.clave_idempotencia not in self._claves:
            self._claves.add(tarea.clave_idempotencia)
            self.pendientes.append(tarea)
        logger.info("Tarea local registrada (%s): %s", tarea.tipo, tarea.clave_idempotencia)
        return tarea

    def encolar_lote_libretas(
        self,
        *,
        trimestre_id: uuid.UUID,
        seccion_id: uuid.UUID,
        clave_idempotencia: str,
    ) -> TareaDespachada:
        return self._registrar(
            TareaDespachada(
                tipo="libreta_lote",
                ruta_destino="/api/v1/internal/tareas/reportes/libretas-lote",
                clave_idempotencia=clave_idempotencia,
                payload={
                    "trimestre_id": str(trimestre_id),
                    "seccion_id": str(seccion_id),
                    "clave_idempotencia": clave_idempotencia,
                },
            )
        )

    def encolar_exportacion(
        self,
        *,
        exportacion_id: uuid.UUID,
        clave_idempotencia: str,
    ) -> TareaDespachada:
        return self._registrar(
            TareaDespachada(
                tipo="exportacion",
                ruta_destino="/api/v1/internal/tareas/reportes/exportacion",
                clave_idempotencia=clave_idempotencia,
                payload={
                    "exportacion_id": str(exportacion_id),
                    "clave_idempotencia": clave_idempotencia,
                },
            )
        )

    def limpiar(self) -> None:
        self.pendientes.clear()
        self._claves.clear()


class EncoladorCloudTasks:
    """Adaptador productivo sobre Google Cloud Tasks con autenticación OIDC (ADR-003)."""

    def __init__(self, configuracion: Configuracion) -> None:
        self._cfg = configuracion

    def _despachar(self, tarea: TareaDespachada) -> TareaDespachada:
        from google.cloud import tasks_v2  # type: ignore[import-untyped]

        cliente = tasks_v2.CloudTasksClient()
        url = f"{self._cfg.tareas_url_base.rstrip('/')}{tarea.ruta_destino}"
        cuerpo = json.dumps(tarea.payload).encode("utf-8")
        peticion: dict[str, Any] = {
            "http_method": tasks_v2.HttpMethod.POST,
            "url": url,
            "headers": {"Content-Type": "application/json"},
            "body": cuerpo,
        }
        if self._cfg.tareas_oidc_service_account:
            peticion["oidc_token"] = {
                "service_account_email": self._cfg.tareas_oidc_service_account,
                "audience": self._cfg.tareas_oidc_audience,
            }
        cliente.create_task(parent=self._cfg.tareas_cola_ruta, task={"http_request": peticion})
        return tarea

    def encolar_lote_libretas(
        self,
        *,
        trimestre_id: uuid.UUID,
        seccion_id: uuid.UUID,
        clave_idempotencia: str,
    ) -> TareaDespachada:
        return self._despachar(
            TareaDespachada(
                tipo="libreta_lote",
                ruta_destino="/api/v1/internal/tareas/reportes/libretas-lote",
                clave_idempotencia=clave_idempotencia,
                payload={
                    "trimestre_id": str(trimestre_id),
                    "seccion_id": str(seccion_id),
                    "clave_idempotencia": clave_idempotencia,
                },
            )
        )

    def encolar_exportacion(
        self,
        *,
        exportacion_id: uuid.UUID,
        clave_idempotencia: str,
    ) -> TareaDespachada:
        return self._despachar(
            TareaDespachada(
                tipo="exportacion",
                ruta_destino="/api/v1/internal/tareas/reportes/exportacion",
                clave_idempotencia=clave_idempotencia,
                payload={
                    "exportacion_id": str(exportacion_id),
                    "clave_idempotencia": clave_idempotencia,
                },
            )
        )


def verificar_token_tarea_interna(
    authorization: str | None,
    *,
    configuracion: Configuracion | None = None,
    verificador_oidc: Callable[[str, str], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Verifica el token Bearer del worker interno (secreto local o OIDC de Google Cloud Tasks)."""
    if not authorization or not authorization.startswith("Bearer "):
        raise ErrorAutenticacionTarea("Falta encabezado Authorization Bearer en el worker interno.")
    token = authorization.removeprefix("Bearer ").strip()
    if not token:
        raise ErrorAutenticacionTarea("Token Bearer vacío en el worker interno.")

    cfg = configuracion or obtener_configuracion()
    if cfg.tareas_modo != "cloud_tasks":
        if not hmac.compare_digest(token, cfg.tareas_secret_local):
            raise ErrorAutenticacionTarea("Token interno de desarrollo inválido.")
        return {"modo": "local"}

    if verificador_oidc is not None:
        claims = verificador_oidc(token, cfg.tareas_oidc_audience)
    else:
        try:
            from google.auth.transport import requests as google_requests  # type: ignore[import-untyped]
            from google.oauth2 import id_token  # type: ignore[import-untyped]

            claims = id_token.verify_oauth2_token(token, google_requests.Request(), cfg.tareas_oidc_audience)
        except Exception as err:
            raise ErrorAutenticacionTarea("Token OIDC inválido o expirado.") from err

    emisor = claims.get("iss")
    if emisor not in {"https://accounts.google.com", "accounts.google.com"}:
        raise ErrorAutenticacionTarea("Emisor OIDC no autorizado.")
    if cfg.tareas_oidc_service_account and claims.get("email") != cfg.tareas_oidc_service_account:
        raise ErrorAutenticacionTarea("Cuenta de servicio OIDC no autorizada.")
    return claims


_encolador_activo: EncoladorTareas | None = None
_ENCOLADOR_LOCAL = EncoladorLocal()


def registrar_encolador_tareas(encolador: EncoladorTareas | None) -> None:
    global _encolador_activo
    _encolador_activo = encolador


def obtener_encolador_tareas(configuracion: Configuracion | None = None) -> EncoladorTareas:
    if _encolador_activo is not None:
        return _encolador_activo
    cfg = configuracion or obtener_configuracion()
    if cfg.tareas_modo == "cloud_tasks":
        return EncoladorCloudTasks(cfg)
    return _ENCOLADOR_LOCAL
