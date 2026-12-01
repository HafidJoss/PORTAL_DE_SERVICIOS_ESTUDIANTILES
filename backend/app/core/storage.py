"""Adaptador de almacenamiento privado de objetos y URLs firmadas de 15 min (ADR-002, RC05)."""

import hashlib
import hmac
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import quote

from .config import Configuracion, obtener_configuracion

TTL_URL_FIRMADA_SEGUNDOS = 900  # 15 minutos exactos (RC05)


@dataclass(frozen=True)
class UrlFirmada:
    """URL firmada temporal emitida para descarga privada de un documento."""

    url: str
    expira_en_segundos: int
    expira_unix: int
    firma: str = ""


class AlmacenamientoObjetos(Protocol):
    """Puerto de almacenamiento privado sin exposición pública."""

    def guardar_bytes(self, ruta_objeto: str, contenido: bytes, *, content_type: str) -> str: ...

    def generar_url_firmada(
        self,
        ruta_objeto: str,
        *,
        nombre_descarga: str,
        ttl_segundos: int = TTL_URL_FIRMADA_SEGUNDOS,
    ) -> UrlFirmada: ...

    def leer_bytes_local(self, ruta_objeto: str) -> bytes: ...


class AlmacenamientoLocal:
    """Almacenamiento privado en disco local con URL firmada HMAC verificable para desarrollo/pruebas."""

    def __init__(
        self,
        *,
        directorio_base: Path | str,
        secreto_firma: str,
        prefijo_url: str = "/api/v1/reportes/descarga-local",
    ) -> None:
        self._base = Path(directorio_base).resolve()
        self._secreto = secreto_firma.encode("utf-8")
        self._prefijo_url = prefijo_url.rstrip("/")

    def _resolver_ruta(self, ruta_objeto: str) -> Path:
        limpia = ruta_objeto.lstrip("/\\")
        destino = (self._base / limpia).resolve()
        if self._base not in destino.parents and destino != self._base:
            raise ValueError("Ruta de objeto fuera del directorio de almacenamiento.")
        return destino

    def guardar_bytes(self, ruta_objeto: str, contenido: bytes, *, content_type: str) -> str:
        destino = self._resolver_ruta(ruta_objeto)
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(contenido)
        return ruta_objeto

    def leer_bytes_local(self, ruta_objeto: str) -> bytes:
        destino = self._resolver_ruta(ruta_objeto)
        if not destino.is_file():
            raise FileNotFoundError(f"No existe el archivo '{ruta_objeto}' en almacenamiento local.")
        return destino.read_bytes()

    def _firmar(self, ruta_objeto: str, exp: int) -> str:
        mensaje = f"{ruta_objeto}:{exp}".encode()
        return hmac.new(self._secreto, mensaje, hashlib.sha256).hexdigest()

    def generar_url_firmada(
        self,
        ruta_objeto: str,
        *,
        nombre_descarga: str,
        ttl_segundos: int = TTL_URL_FIRMADA_SEGUNDOS,
    ) -> UrlFirmada:
        ttl = min(max(int(ttl_segundos), 1), TTL_URL_FIRMADA_SEGUNDOS)
        exp = int(time.time()) + ttl
        firma = self._firmar(ruta_objeto, exp)
        url = (
            f"{self._prefijo_url}?ruta={quote(ruta_objeto, safe='')}"
            f"&nombre={quote(nombre_descarga, safe='')}&exp={exp}&firma={firma}"
        )
        return UrlFirmada(url=url, expira_en_segundos=ttl, expira_unix=exp, firma=firma)

    def verificar_url_firmada(self, ruta_objeto: str, *, exp: int, firma: str) -> bool:
        if exp < int(time.time()):
            return False
        esperada = self._firmar(ruta_objeto, exp)
        return hmac.compare_digest(esperada, firma)


def _credenciales_por_defecto() -> Any:
    import google.auth  # type: ignore[import-untyped]

    credenciales, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
    return credenciales


class AlmacenamientoGCS:
    """Adaptador productivo sobre Google Cloud Storage privado con Signed URLs v4 (ADR-002)."""

    def __init__(self, *, bucket: str, proveedor_credenciales: Callable[[], Any] | None = None) -> None:
        self._bucket_nombre = bucket
        self._proveedor_credenciales = proveedor_credenciales or _credenciales_por_defecto

    def _parametros_firma(self) -> dict[str, str]:
        """En Cloud Run no hay clave privada: la firma v4 se delega a IAM signBlob con un token de acceso."""
        from google.auth.credentials import Signing  # type: ignore[import-untyped]
        from google.auth.transport import requests as google_requests  # type: ignore[import-untyped]

        credenciales = self._proveedor_credenciales()
        if isinstance(credenciales, Signing):
            return {}
        credenciales.refresh(google_requests.Request())
        return {
            "service_account_email": credenciales.service_account_email,
            "access_token": credenciales.token,
        }

    def _obtener_bucket(self):
        from google.cloud import storage  # type: ignore[import-untyped]

        cliente = storage.Client()
        return cliente.bucket(self._bucket_nombre)

    def guardar_bytes(self, ruta_objeto: str, contenido: bytes, *, content_type: str) -> str:
        blob = self._obtener_bucket().blob(ruta_objeto)
        blob.upload_from_string(contenido, content_type=content_type)
        return ruta_objeto

    def generar_url_firmada(
        self,
        ruta_objeto: str,
        *,
        nombre_descarga: str,
        ttl_segundos: int = TTL_URL_FIRMADA_SEGUNDOS,
    ) -> UrlFirmada:
        from datetime import timedelta

        ttl = min(max(int(ttl_segundos), 1), TTL_URL_FIRMADA_SEGUNDOS)
        blob = self._obtener_bucket().blob(ruta_objeto)
        url = blob.generate_signed_url(
            version="v4",
            expiration=timedelta(seconds=ttl),
            method="GET",
            response_disposition=f'attachment; filename="{nombre_descarga}"',
            **self._parametros_firma(),
        )
        return UrlFirmada(url=url, expira_en_segundos=ttl, expira_unix=int(time.time()) + ttl)

    def leer_bytes_local(self, ruta_objeto: str) -> bytes:
        raise NotImplementedError("AlmacenamientoGCS solo entrega documentos mediante URL firmada v4.")


_almacenamiento_activo: AlmacenamientoObjetos | None = None


def registrar_almacenamiento(almacenamiento: AlmacenamientoObjetos | None) -> None:
    """Permite inyectar un almacenamiento personalizado en pruebas."""
    global _almacenamiento_activo
    _almacenamiento_activo = almacenamiento


def obtener_almacenamiento(configuracion: Configuracion | None = None) -> AlmacenamientoObjetos:
    """Construye o devuelve el adaptador de almacenamiento configurado (`local` o `gcs`)."""
    if _almacenamiento_activo is not None:
        return _almacenamiento_activo
    cfg = configuracion or obtener_configuracion()
    if cfg.storage_modo == "gcs":
        return AlmacenamientoGCS(bucket=cfg.storage_bucket)
    return AlmacenamientoLocal(directorio_base=cfg.storage_local_dir, secreto_firma=cfg.secreto_jwt)
