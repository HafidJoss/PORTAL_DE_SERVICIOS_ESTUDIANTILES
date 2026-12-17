"""Configuración compartida y cliente ASGI en memoria para pruebas sin red."""

import asyncio
import selectors
import time

import httpx
from fastapi import FastAPI


class _NoSocketSelector(selectors.BaseSelector):
    """Selector mínimo en memoria para entornos donde socketpair está restringido."""

    def register(self, fileobj, events, data=None):
        return selectors.SelectorKey(fileobj, 0, events, data)

    def unregister(self, fileobj):
        return None

    def modify(self, fileobj, events, data=None):
        return None

    def select(self, timeout=None):
        if timeout is None or timeout > 0:
            time.sleep(min(timeout or 0.005, 0.005))
        return []

    def close(self):
        return None

    def get_map(self):
        return {}


class _NoSocketLoop(asyncio.SelectorEventLoop):
    """Event loop ASGI en memoria que no abre sockets locales."""

    def __init__(self) -> None:
        super().__init__(selector=_NoSocketSelector())

    def _make_self_pipe(self) -> None:
        self._ssock = None
        self._csock = None

    def _close_self_pipe(self) -> None:
        pass

    def _write_to_self(self) -> None:
        pass


class _InMemoryASGITransport(httpx.BaseTransport):
    """Ejecuta una aplicación ASGI (FastAPI) directamente en memoria."""

    def __init__(self, app: FastAPI) -> None:
        self.app = app

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": request.method,
            "scheme": request.url.scheme,
            "path": request.url.path,
            "raw_path": request.url.raw_path,
            "query_string": request.url.query,
            "headers": [(k.lower(), v) for k, v in request.headers.raw],
            "client": ("127.0.0.1", 0),
            "server": ("testserver", 80),
        }
        body = request.read()
        enviado = False

        async def receive():
            nonlocal enviado
            if not enviado:
                enviado = True
                return {"type": "http.request", "body": body, "more_body": False}
            return {"type": "http.disconnect"}

        status = 500
        headers: list[tuple[bytes, bytes]] = []
        chunks: list[bytes] = []

        async def send(msg):
            nonlocal status, headers
            if msg["type"] == "http.response.start":
                status = msg["status"]
                headers = msg.get("headers", [])
            elif msg["type"] == "http.response.body":
                chunks.append(msg.get("body", b""))

        loop = _NoSocketLoop()
        try:
            asyncio.set_event_loop(loop)
            loop.run_until_complete(self.app(scope, receive, send))
        finally:
            asyncio.set_event_loop(None)
            loop.close()

        return httpx.Response(
            status_code=status,
            headers=headers,
            content=b"".join(chunks),
        )


def crear_cliente(app: FastAPI) -> httpx.Client:
    """Devuelve un cliente HTTP síncrono conectado en memoria a la app FastAPI."""
    return httpx.Client(
        transport=_InMemoryASGITransport(app),
        base_url="http://testserver",
    )


# --- Infraestructura de pruebas con PostgreSQL 16 real (docs/06-estandares/tdd.md) ---------------

import os  # noqa: E402
from collections.abc import Iterator  # noqa: E402
from pathlib import Path  # noqa: E402

import pytest  # noqa: E402
import sqlalchemy as sa  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

RAIZ_BACKEND = Path(__file__).resolve().parents[1]
ROL_APLICACION = "portalApp"


def _docker_disponible() -> bool:
    try:
        import docker

        docker.from_env().ping()
        return True
    except Exception:
        return False


def _crear_rol_aplicacion(url: str) -> None:
    motor = sa.create_engine(url, isolation_level="AUTOCOMMIT")
    with motor.connect() as conexion:
        conexion.execute(
            sa.text(
                f"""DO $$ BEGIN
                    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{ROL_APLICACION}') THEN
                        CREATE ROLE "{ROL_APLICACION}" LOGIN PASSWORD '{ROL_APLICACION}';
                    END IF;
                END $$;"""
            )
        )
    motor.dispose()


def configuracion_alembic(url: str) -> Config:
    configuracion = Config(str(RAIZ_BACKEND / "alembic.ini"))
    configuracion.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    configuracion.attributes["sin_logging"] = True
    return configuracion


@pytest.fixture(scope="session")
def url_bd_pruebas() -> Iterator[str]:
    """PostgreSQL 16 desechable (testcontainers) o DATABASE_URL_PRUEBAS si está definida."""
    url = os.environ.get("DATABASE_URL_PRUEBAS")
    if url:
        _crear_rol_aplicacion(url)
        yield url
        return
    if not _docker_disponible():
        pytest.skip("Docker no está disponible y DATABASE_URL_PRUEBAS no está definida")

    from testcontainers.community.postgres import PostgresContainer

    with PostgresContainer("postgres:16-alpine", driver="psycopg") as contenedor:
        url = contenedor.get_connection_url()
        _crear_rol_aplicacion(url)
        yield url


@pytest.fixture(scope="session")
def motor_pruebas(url_bd_pruebas: str) -> Iterator[sa.Engine]:
    command.upgrade(configuracion_alembic(url_bd_pruebas), "head")
    motor = sa.create_engine(url_bd_pruebas)
    yield motor
    motor.dispose()


@pytest.fixture
def sesion_bd(motor_pruebas: sa.Engine) -> Iterator[Session]:
    """Sesión dentro de una transacción externa que se revierte al final de cada prueba.

    Los commit del código bajo prueba solo liberan savepoints, de modo que cada prueba
    empieza con la base vacía. El catálogo CNEB que carga la migración `0004` también se
    vacía dentro de esa transacción; su carga se prueba en `test_integracion_migracion_cneb.py`.
    Para leerlo tal como queda tras migrar, usar `sesion_bd_con_catalogo`.
    """
    yield from _sesion_en_transaccion(motor_pruebas, vaciar_catalogo=True)


@pytest.fixture
def sesion_bd_con_catalogo(motor_pruebas: sa.Engine) -> Iterator[Session]:
    """Como `sesion_bd`, pero conserva el catálogo CNEB oficial que deja la migración."""
    yield from _sesion_en_transaccion(motor_pruebas, vaciar_catalogo=False)


def _sesion_en_transaccion(motor_pruebas: sa.Engine, *, vaciar_catalogo: bool) -> Iterator[Session]:
    conexion = motor_pruebas.connect()
    transaccion = conexion.begin()
    if vaciar_catalogo:
        for tabla in ("capacidad", "competencia", "asignatura"):
            conexion.execute(sa.text(f"DELETE FROM {tabla}"))
    sesion = Session(bind=conexion, join_transaction_mode="create_savepoint", expire_on_commit=False)
    try:
        yield sesion
    finally:
        sesion.close()
        transaccion.rollback()
        conexion.close()


@pytest.fixture
def app_bd(sesion_bd: Session) -> FastAPI:
    """App FastAPI cuya sesión por petición es `sesion_bd` (mismo Unit of Work que producción)."""
    return _app_con_sesion(sesion_bd)


@pytest.fixture
def app_bd_con_catalogo(sesion_bd_con_catalogo: Session) -> FastAPI:
    """Como `app_bd`, pero sobre la base con el catálogo CNEB oficial que deja la migración."""
    return _app_con_sesion(sesion_bd_con_catalogo)


def _app_con_sesion(sesion_bd: Session) -> FastAPI:
    from app.core.database import obtener_sesion_bd
    from app.main import crear_app

    app = crear_app()

    def _sesion_de_prueba() -> Iterator[Session]:
        # Confirma lo preparado por la prueba (GIVEN) para que un error en la petición
        # revierta solo los cambios de esa petición, como ocurre en producción.
        sesion_bd.commit()
        try:
            yield sesion_bd
            sesion_bd.commit()
        except Exception:
            sesion_bd.rollback()
            raise
        finally:
            sesion_bd.expire_all()

    app.dependency_overrides[obtener_sesion_bd] = _sesion_de_prueba
    return app


def iniciar_sesion(cliente: httpx.Client, documento: str, contrasena: str) -> httpx.Response:
    """Ingresa con credenciales reales y deja listo el header anti-CSRF para las mutaciones."""
    respuesta = cliente.post("/api/v1/identidad/login", json={"dni": documento, "contrasena": contrasena})
    csrf = cliente.cookies.get("csrf_token")
    if csrf:
        cliente.headers["X-CSRF-Token"] = csrf
    return respuesta


# --- App para módulos que aún responden con datos fijos (transición de la Fase 5) ----------------

MAPA_PERTENENCIA_DEMO: dict[str, set[str]] = {"apo-demo-1": {"est-demo-1", "est-demo-2"}}


def crear_app_prueba(rol: str = "administrador") -> FastAPI:
    """App con un usuario autenticado falso y la pertenencia de demostración.

    Sirve para las pruebas de contrato de los módulos que todavía no migran a PostgreSQL: su
    lógica no depende de la sesión real, pero sus endpoints ya exigen `exigir_roles`.
    """
    import uuid
    from datetime import UTC, datetime

    from app.core.pertenencia import obtener_verificador_pertenencia, verificador_desde_mapa
    from app.main import crear_app
    from app.modules.identidad.dependencies import obtener_usuario_actual
    from app.modules.identidad.service import UsuarioAutenticado

    actor = UsuarioAutenticado(
        id=uuid.uuid4(),
        rol=rol,
        documento="10456723",
        version_sesion=0,
        inicio_sesion=datetime.now(UTC),
        csrf="csrf-de-prueba",
    )
    app = crear_app()
    app.dependency_overrides[obtener_usuario_actual] = lambda: actor
    app.dependency_overrides[obtener_verificador_pertenencia] = lambda: verificador_desde_mapa(MAPA_PERTENENCIA_DEMO)
    return app
