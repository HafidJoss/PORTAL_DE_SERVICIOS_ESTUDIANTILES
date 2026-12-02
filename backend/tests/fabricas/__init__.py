"""Fábricas de datos para pruebas de integración con PostgreSQL.

Escriben directamente en las tablas para preparar el escenario (GIVEN); el código bajo prueba
siempre pasa por sus capas.
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from sqlalchemy.orm import Session

from app.core.roles import ROLES_PERSONAL
from app.core.seguridad import hashear_contrasena
from app.modules.identidad.models import AvisoPrivacidad, CodigoActivacion, Usuario
from app.modules.personas.models import Estudiante, Persona, Personal, VinculoApoderado

CONTRASENA_PRUEBA = "Portal2026!"


@dataclass
class CuentaPrueba:
    usuario: Usuario
    persona: Persona
    documento: str
    contrasena: str | None
    estudiante: Estudiante | None = None
    personal: Personal | None = None


def crear_aviso(sesion: Session, numero_version: str = "2026.1") -> AvisoPrivacidad:
    aviso = AvisoPrivacidad(
        numeroVersion=numero_version,
        contenido="Tratamiento de datos personales conforme a la Ley N.º 29733.",
        vigenteDesde=date(2026, 3, 1),
    )
    sesion.add(aviso)
    sesion.flush()
    return aviso


def crear_cuenta(
    sesion: Session,
    *,
    rol: str,
    documento: str,
    nombres: str = "Ana",
    apellidos: str = "Torres Lapa",
    estado: str = "activa",
    contrasena: str | None = CONTRASENA_PRUEBA,
    codigo_siagie: str | None = None,
) -> CuentaPrueba:
    """Crea usuario + persona y, según el rol, la fila de estudiante o de personal."""
    usuario = Usuario(
        documento=documento,
        rol=rol,
        estado=estado,
        hashContrasena=hashear_contrasena(contrasena) if contrasena else None,
    )
    sesion.add(usuario)
    sesion.flush()
    persona = Persona(usuarioId=usuario.id, documento=documento, nombres=nombres, apellidos=apellidos)
    sesion.add(persona)
    sesion.flush()

    cuenta = CuentaPrueba(usuario=usuario, persona=persona, documento=documento, contrasena=contrasena)
    if rol == "estudiante":
        cuenta.estudiante = Estudiante(personaId=persona.id, codigoSiagie=codigo_siagie or f"051234{documento}")
        sesion.add(cuenta.estudiante)
    elif rol in ROLES_PERSONAL:
        cuenta.personal = Personal(personaId=persona.id, cargo=rol)
        sesion.add(cuenta.personal)
    sesion.flush()
    return cuenta


def vincular_apoderado(sesion: Session, apoderado: CuentaPrueba, estudiante: CuentaPrueba) -> VinculoApoderado:
    assert estudiante.estudiante is not None
    vinculo = VinculoApoderado(
        apoderadoId=apoderado.persona.id, estudianteId=estudiante.estudiante.id, esPrincipal=True
    )
    sesion.add(vinculo)
    sesion.flush()
    return vinculo


def crear_codigo(
    sesion: Session,
    usuario: Usuario,
    codigo: str = "K7M2QX",
    *,
    expira_en: datetime | None = None,
    usado_en: datetime | None = None,
) -> CodigoActivacion:
    registro = CodigoActivacion(
        usuarioId=usuario.id,
        codigoHash=hashear_contrasena(codigo),
        expiraEn=expira_en or datetime.now(UTC) + timedelta(hours=72),
        usadoEn=usado_en,
    )
    sesion.add(registro)
    sesion.flush()
    return registro
