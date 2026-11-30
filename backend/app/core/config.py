"""Configuración del backend leída desde variables de entorno o `.env` (ADR-007)."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

_RAIZ_BACKEND = Path(__file__).resolve().parents[2]
_RAIZ_REPOSITORIO = _RAIZ_BACKEND.parent


class Configuracion(BaseSettings):
    """Parámetros de conexión y del pool de PostgreSQL."""

    model_config = SettingsConfigDict(
        env_file=(_RAIZ_REPOSITORIO / ".env", _RAIZ_BACKEND / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Conexión del rol propietario (portalMigrador): la usa Alembic.
    database_url: str = "postgresql+psycopg://portalMigrador:portalMigrador@localhost:5432/portal"
    # Conexión del rol operativo (portalApp): la usará la API. Si falta, se usa database_url.
    database_url_app: str | None = None
    db_pool_size: int = 5
    db_max_overflow: int = 5
    db_pool_timeout: int = 30

    # Sesión (ADR-004). El secreto por defecto solo sirve en local: en Cloud Run viene de Secret Manager.
    secreto_jwt: str = "solo-desarrollo-local-cambiar-en-produccion-0123456789"
    cookie_segura: bool = False
    minutos_token: int = 30
    minutos_renovacion: int = 15
    horas_maximas_sesion: int = 8
    intentos_maximos: int = 5
    minutos_bloqueo: int = 15
    horas_vigencia_codigo: int = 72
    # Número de proxies confiables delante del backend (ADR-005, Cloud Run / Firebase Hosting = 1).
    proxies_confiables: int = 1

    # Datos institucionales del perfil de sesión.
    nombre_institucion: str = "G.U.E. Mariscal Cáceres"
    alcance_institucion: str = "Primaria y Secundaria"

    # Semilla de desarrollo (scripts/semilla_desarrollo.py).
    semilla_contrasena: str = "Portal2026!"

    # Almacenamiento privado de documentos (ADR-002, RC05).
    storage_modo: str = "local"  # "local" | "gcs"
    storage_bucket: str = "portal-documentos-privados"
    storage_local_dir: str = str(_RAIZ_BACKEND / ".storage_local")

    # Tareas asíncronas y verificación OIDC (ADR-003).
    tareas_modo: str = "local"  # "local" | "cloud_tasks"
    tareas_cola_ruta: str = "projects/portal-dev/locations/southamerica-east1/queues/reportes"
    tareas_url_base: str = "http://localhost:8000"
    tareas_oidc_service_account: str = ""
    tareas_oidc_audience: str = "https://portal.mariscalcaceres.edu.pe"
    tareas_secret_local: str = "token-interno-solo-desarrollo-local"

    @property
    def url_aplicacion(self) -> str:
        return self.database_url_app or self.database_url


@lru_cache
def obtener_configuracion() -> Configuracion:
    return Configuracion()
