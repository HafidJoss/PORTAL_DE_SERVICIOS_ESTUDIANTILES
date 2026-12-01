"""Prepara los roles del portal en Cloud SQL, equivalente a scripts/initdb/01_roles.sql (ADR-005).

En Cloud SQL no hay superusuario: portalMigrador se crea con `gcloud sql users create` y pertenece a
cloudsqlsuperuser. Este script, ejecutado como portalMigrador (DATABASE_URL), lo deja como dueño de la
base `portal` y crea portalApp con SQL para que NO herede los privilegios de cloudsqlsuperuser.

Uso (job de Cloud Run con los secretos db-url-migrador y bd-clave-app):
    DATABASE_URL=... PORTAL_APP_CLAVE=... python -m scripts.preparar_roles_cloudsql

Es idempotente: si portalApp ya existe, solo actualiza su contraseña.
"""

import os
import sys

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from app.core.config import obtener_configuracion

ROL_MIGRADOR = "portalMigrador"
ROL_APLICACION = "portalApp"


def main() -> int:
    clave_app = os.environ.get("PORTAL_APP_CLAVE", "")
    if len(clave_app) < 24:
        print("PORTAL_APP_CLAVE es obligatoria y debe tener al menos 24 caracteres.", file=sys.stderr)
        return 1

    url = obtener_configuracion().database_url
    base = make_url(url).database
    motor = create_engine(url, isolation_level="AUTOCOMMIT")
    with motor.connect() as conexion:
        conexion.execute(text(f'ALTER DATABASE "{base}" OWNER TO "{ROL_MIGRADOR}"'))
        existe = conexion.scalar(text("SELECT 1 FROM pg_roles WHERE rolname = :rol"), {"rol": ROL_APLICACION})
        accion = "ALTER" if existe else "CREATE"
        # La contraseña no admite parámetros enlazados en DDL; se escapa como literal de PostgreSQL.
        literal = clave_app.replace("'", "''")
        conexion.execute(text(f"{accion} ROLE \"{ROL_APLICACION}\" LOGIN PASSWORD '{literal}'"))
        conexion.execute(text(f'GRANT CONNECT ON DATABASE "{base}" TO "{ROL_APLICACION}"'))
        miembros = conexion.scalars(
            text(
                "SELECT r.rolname FROM pg_auth_members m JOIN pg_roles r ON r.oid = m.roleid "
                "JOIN pg_roles u ON u.oid = m.member WHERE u.rolname = :rol"
            ),
            {"rol": ROL_APLICACION},
        ).all()
    motor.dispose()

    print(f"Base '{base}' con dueño {ROL_MIGRADOR}; rol {ROL_APLICACION} {'actualizado' if existe else 'creado'}.")
    print(f"Roles heredados por {ROL_APLICACION}: {', '.join(miembros) or 'ninguno'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
