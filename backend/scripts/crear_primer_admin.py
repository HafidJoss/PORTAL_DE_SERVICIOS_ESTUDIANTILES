"""Crea el primer administrador en una base de producción vacía.

Uso, desde backend/ (en Cloud Run se ejecuta como job con DATABASE_URL del rol portalMigrador):
    ADMIN_DOCUMENTO=40112233 ADMIN_NOMBRES="Ana" ADMIN_APELLIDOS="Quispe Rojas" \
        python -m scripts.crear_primer_admin

La cuenta queda pendiente y el script imprime un código de activación de un solo uso. La persona
activa su cuenta en la pantalla de ingreso y elige ella misma su contraseña, así ninguna
contraseña pasa por la terminal ni por los logs. Se niega a ejecutarse si ya existe un administrador.
"""

import os
import re
import sys

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import obtener_configuracion
from scripts.semilla_desarrollo import CuentaDemo, ResumenSemilla, _asegurar_aviso, _crear_cuenta

ROL_ADMINISTRADOR = "administrador"
_PATRON_DNI = re.compile(r"^\d{8}$")


class PrimerAdminError(Exception):
    """El primer administrador no se puede crear con los datos o el estado actuales."""


def crear_primer_admin(sesion: Session, *, documento: str, nombres: str, apellidos: str) -> str:
    """Crea la cuenta pendiente del primer administrador y devuelve su código de activación."""
    from app.modules.identidad.models import Usuario

    if not _PATRON_DNI.fullmatch(documento):
        raise PrimerAdminError("El documento debe tener exactamente 8 dígitos.")
    if not nombres.strip() or not apellidos.strip():
        raise PrimerAdminError("Los nombres y apellidos son obligatorios.")
    if sesion.scalar(select(Usuario.id).where(Usuario.rol == ROL_ADMINISTRADOR).limit(1)) is not None:
        raise PrimerAdminError("Ya existe un administrador; las demás cuentas se crean desde el portal.")
    if sesion.scalar(select(Usuario.id).where(Usuario.documento == documento)) is not None:
        raise PrimerAdminError(f"Ya existe una cuenta con el documento {documento}.")

    _asegurar_aviso(sesion)
    resumen = ResumenSemilla()
    cuenta = CuentaDemo(documento, ROL_ADMINISTRADOR, nombres.strip(), apellidos.strip(), estado="pendiente")
    _crear_cuenta(sesion, cuenta, hash_contrasena="", resumen=resumen)
    return resumen.codigos_pendientes[documento]


def main() -> int:
    documento = os.environ.get("ADMIN_DOCUMENTO", "")
    nombres = os.environ.get("ADMIN_NOMBRES", "")
    apellidos = os.environ.get("ADMIN_APELLIDOS", "")

    from app.core.database import crear_motor

    motor = crear_motor(obtener_configuracion().database_url)
    try:
        with Session(motor) as sesion:
            codigo = crear_primer_admin(sesion, documento=documento, nombres=nombres, apellidos=apellidos)
            sesion.commit()
    except PrimerAdminError as error:
        print(f"No se creó el administrador: {error}", file=sys.stderr)
        return 1
    finally:
        motor.dispose()

    horas = obtener_configuracion().horas_vigencia_codigo
    print(f"Administrador {documento} creado en estado pendiente.")
    print(f"Código de activación (un solo uso, vence en {horas} h): {codigo}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
