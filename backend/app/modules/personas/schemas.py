"""Esquemas Pydantic de entrada y salida para el módulo de personas (RF04, RF14)."""

from typing import Literal

from pydantic import BaseModel, Field

from app.modules.identidad.schemas import RolUsuario

EstadoCuentaPersona = Literal["activa", "pendiente", "bloqueada"]
FiltroEstadoCuenta = Literal["todas", "activa", "pendiente", "bloqueada"]


class CuentaPersonaOut(BaseModel):
    """Resumen público de una cuenta del directorio administrativo."""

    id: str
    nombre: str
    dni: str
    rol: RolUsuario
    estado: EstadoCuentaPersona
    ultimo_acceso: str
    extra: str = ""
    codigo_activacion: str | None = None
    codigo_siagie: str | None = None


class ListaCuentasPersonasOut(BaseModel):
    """Listado filtrable de cuentas con contadores por estado."""

    total: int
    activas: int
    pendientes: int
    bloqueadas: int
    cuentas: list[CuentaPersonaOut]


class CuentaPersonaCreateIn(BaseModel):
    """Solicitud de alta de nueva cuenta por DNI."""

    nombre: str = Field(..., min_length=3, max_length=160)
    dni: str = Field(..., min_length=1, max_length=12)
    rol: RolUsuario


class CuentaPersonaUpdateIn(BaseModel):
    """Solicitud de edición de datos básicos de una cuenta."""

    nombre: str = Field(..., min_length=3, max_length=160)
    dni: str = Field(..., min_length=1, max_length=12)
    rol: RolUsuario


class CuentaCodigoGeneradoOut(BaseModel):
    """Respuesta al crear cuenta o restablecer contraseña con código de un solo uso."""

    cuenta: CuentaPersonaOut
    codigo_activacion: str
    mensaje: str


class CambiarEstadoCuentaIn(BaseModel):
    """Solicitud para bloquear o desbloquear una cuenta."""

    estado: Literal["activa", "bloqueada"]


class VinculoCreateIn(BaseModel):
    """Solicitud para vincular un apoderado con un estudiante que ya tiene ficha (RF04)."""

    estudiante_persona_id: str = Field(..., min_length=1)
    parentesco: str = Field(..., min_length=1, max_length=40)
    es_principal: bool = False


class VinculoHijoOut(BaseModel):
    """Estudiante vinculado a una cuenta de apoderado."""

    estudiante_persona_id: str
    estudiante_id: str
    nombre: str
    dni: str
    codigo_siagie: str
    parentesco: str
    es_principal: bool


class VinculosApoderadoOut(BaseModel):
    """Listado de hijos vinculados a una cuenta de apoderado (RF04, DA05)."""

    apoderado_persona_id: str
    apoderado_nombre: str
    vinculos: list[VinculoHijoOut]
