"""Semilla idempotente de datos de desarrollo (solo bases locales).

Uso, desde backend/:
    python -m scripts.semilla_desarrollo      (o .\\scripts\\bd.ps1 sembrar)

Crea el aviso de privacidad vigente, una cuenta activa por rol con la contraseña
SEMILLA_CONTRASENA (por defecto Portal2026!), el vínculo del apoderado con dos estudiantes y una
cuenta pendiente cuyo código de activación se imprime.
"""

import sys
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.core.config import obtener_configuracion
from app.core.roles import ROLES_PERSONAL
from app.core.seguridad import hashear_contrasena
from app.modules.identidad.models import AvisoPrivacidad, CodigoActivacion, Usuario
from app.modules.identidad.reglas import generar_codigo_activacion
from app.modules.personas.models import Estudiante, Persona, Personal, VinculoApoderado

_HOSTS_LOCALES = {"localhost", "127.0.0.1", "::1"}


@dataclass(frozen=True)
class CuentaDemo:
    documento: str
    rol: str
    nombres: str
    apellidos: str
    estado: str = "activa"
    codigo_siagie: str | None = None


CUENTAS_DEMO: tuple[CuentaDemo, ...] = (
    CuentaDemo("10456723", "administrador", "Marco", "Ayala Sulca"),
    CuentaDemo("09871245", "direccion", "Gloria", "Mendoza Yupanqui"),
    CuentaDemo("40128833", "secretariaAcademica", "Patricia", "Vílchez Sulca"),
    CuentaDemo("41257836", "docente", "Julio", "Gamboa Rojas"),
    CuentaDemo("20045671", "auxiliar", "Héctor", "Palomino Ayala"),
    CuentaDemo("72458193", "estudiante", "Luis Ángel", "Quispe Huamán", codigo_siagie="05123487210042"),
    CuentaDemo("78120046", "estudiante", "Sofía", "Quispe Huamán", codigo_siagie="05123487210187"),
    CuentaDemo("40871256", "apoderado", "Rosa", "Huamán Ccori"),
    CuentaDemo("45876102", "docente", "Lucía", "Tineo Prado", estado="pendiente"),
)
VINCULOS_DEMO: tuple[tuple[str, str], ...] = (("40871256", "72458193"), ("40871256", "78120046"))


@dataclass
class ResumenSemilla:
    creadas: int = 0
    codigos_pendientes: dict[str, str] = field(default_factory=dict)


def es_url_local(url: str) -> bool:
    return make_url(url).host in _HOSTS_LOCALES


def _asegurar_aviso(sesion: Session) -> None:
    if sesion.scalar(select(AvisoPrivacidad).where(AvisoPrivacidad.numeroVersion == "2026.1")) is None:
        sesion.add(
            AvisoPrivacidad(
                numeroVersion="2026.1",
                vigenteDesde=date(2026, 3, 1),
                contenido=(
                    "La I.E. Emblemática Mariscal Cáceres trata los datos personales y académicos de "
                    "estudiantes y apoderados conforme a la Ley N.º 29733 y el D. S. N.º 016-2024-JUS "
                    "exclusivamente para fines educativos y de seguimiento escolar."
                ),
            )
        )
        sesion.flush()


def _crear_cuenta(sesion: Session, cuenta: CuentaDemo, hash_contrasena: str, resumen: ResumenSemilla) -> None:
    activa = cuenta.estado == "activa"
    usuario = Usuario(
        documento=cuenta.documento,
        rol=cuenta.rol,
        estado=cuenta.estado,
        hashContrasena=hash_contrasena if activa else None,
    )
    sesion.add(usuario)
    sesion.flush()
    persona = Persona(usuarioId=usuario.id, documento=cuenta.documento, nombres=cuenta.nombres, apellidos=cuenta.apellidos)
    sesion.add(persona)
    sesion.flush()
    if cuenta.rol == "estudiante":
        sesion.add(Estudiante(personaId=persona.id, codigoSiagie=cuenta.codigo_siagie))
    elif cuenta.rol in ROLES_PERSONAL:
        sesion.add(Personal(personaId=persona.id, cargo=cuenta.rol))
    if not activa:
        codigo = generar_codigo_activacion()
        sesion.add(
            CodigoActivacion(
                usuarioId=usuario.id,
                codigoHash=hashear_contrasena(codigo),
                expiraEn=datetime.now(UTC) + timedelta(hours=obtener_configuracion().horas_vigencia_codigo),
            )
        )
        resumen.codigos_pendientes[cuenta.documento] = codigo
    sesion.flush()
    resumen.creadas += 1


def _asegurar_vinculos(sesion: Session) -> None:
    for documento_apoderado, documento_estudiante in VINCULOS_DEMO:
        apoderado = sesion.scalar(select(Persona).where(Persona.documento == documento_apoderado))
        estudiante = sesion.scalar(
            select(Estudiante).join(Persona, Persona.id == Estudiante.personaId).where(Persona.documento == documento_estudiante)
        )
        existe = sesion.scalar(
            select(VinculoApoderado).where(
                VinculoApoderado.apoderadoId == apoderado.id, VinculoApoderado.estudianteId == estudiante.id
            )
        )
        if existe is None:
            sesion.add(VinculoApoderado(apoderadoId=apoderado.id, estudianteId=estudiante.id, esPrincipal=True))
    sesion.flush()


def sembrar(sesion: Session, *, contrasena: str) -> ResumenSemilla:
    """Crea lo que falte; las cuentas existentes (por documento) no se tocan."""
    resumen = ResumenSemilla()
    _asegurar_aviso(sesion)
    hash_contrasena = hashear_contrasena(contrasena)
    existentes = set(sesion.scalars(select(Usuario.documento)))
    for cuenta in CUENTAS_DEMO:
        if cuenta.documento not in existentes:
            _crear_cuenta(sesion, cuenta, hash_contrasena, resumen)
    _asegurar_vinculos(sesion)
    return resumen


def main() -> int:
    configuracion = obtener_configuracion()
    if not es_url_local(configuracion.database_url):
        print("La semilla de desarrollo solo se ejecuta contra una base local (localhost o 127.0.0.1).", file=sys.stderr)
        return 1

    from app.core.database import crear_motor

    motor = crear_motor(configuracion.database_url)
    with Session(motor) as sesion:
        resumen = sembrar(sesion, contrasena=configuracion.semilla_contrasena)
        sesion.commit()
    motor.dispose()

    print(f"Cuentas nuevas: {resumen.creadas}. Contraseña de las cuentas activas: SEMILLA_CONTRASENA.")
    for cuenta in CUENTAS_DEMO:
        print(f"  {cuenta.documento}  {cuenta.rol:<20} {cuenta.nombres} {cuenta.apellidos} ({cuenta.estado})")
    for documento, codigo in resumen.codigos_pendientes.items():
        print(f"Código de activación de {documento}: {codigo}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
