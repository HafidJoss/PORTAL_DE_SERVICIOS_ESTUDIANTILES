"""Entorno de Alembic: compara los models.py registrados con la base (Code-First)."""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool

from app.core.config import obtener_configuracion
from app.core.modelos_registro import metadata

config = context.config

if config.config_file_name is not None and not config.attributes.get("sin_logging"):
    fileConfig(config.config_file_name)

OPCIONES_COMPARACION = {
    "target_metadata": metadata,
    "compare_type": True,
    "compare_server_default": True,
}


def _url() -> str:
    # Las pruebas inyectan sqlalchemy.url; en el uso normal se toma DATABASE_URL.
    return config.get_main_option("sqlalchemy.url") or obtener_configuracion().database_url


def ejecutar_sin_conexion() -> None:
    context.configure(url=_url(), literal_binds=True, dialect_opts={"paramstyle": "named"}, **OPCIONES_COMPARACION)
    with context.begin_transaction():
        context.run_migrations()


def ejecutar_con_conexion() -> None:
    conexion_externa = config.attributes.get("connection")
    if conexion_externa is not None:
        context.configure(connection=conexion_externa, **OPCIONES_COMPARACION)
        with context.begin_transaction():
            context.run_migrations()
        return

    motor = create_engine(_url(), poolclass=pool.NullPool)
    with motor.connect() as conexion:
        context.configure(connection=conexion, **OPCIONES_COMPARACION)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    ejecutar_sin_conexion()
else:
    ejecutar_con_conexion()
