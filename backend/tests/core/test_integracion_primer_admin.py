# Spec: identidad · Requirement: Activación de cuenta con código de un solo uso (RF14, AC04)
"""Pruebas del script que crea el primer administrador en una base de producción vacía."""

import pytest
from sqlalchemy import select

from app.core.seguridad import verificar_contrasena
from app.modules.identidad.models import AvisoPrivacidad, CodigoActivacion, Usuario
from app.modules.personas.models import Persona, Personal
from scripts.crear_primer_admin import PrimerAdminError, crear_primer_admin


def test_crea_admin_pendiente_con_codigo_de_activacion_y_aviso_vigente(sesion_bd):
    codigo = crear_primer_admin(sesion_bd, documento="40112233", nombres="Ana", apellidos="Quispe Rojas")

    usuario = sesion_bd.scalar(select(Usuario).where(Usuario.documento == "40112233"))
    assert usuario is not None
    assert usuario.rol == "administrador"
    assert usuario.estado == "pendiente"
    assert usuario.hashContrasena is None

    persona = sesion_bd.scalar(select(Persona).where(Persona.usuarioId == usuario.id))
    assert persona is not None and persona.nombres == "Ana"
    assert sesion_bd.scalar(select(Personal).where(Personal.personaId == persona.id)).cargo == "administrador"

    registro = sesion_bd.scalar(select(CodigoActivacion).where(CodigoActivacion.usuarioId == usuario.id))
    assert verificar_contrasena(registro.codigoHash, codigo)
    assert sesion_bd.scalar(select(AvisoPrivacidad)) is not None


def test_rechaza_crear_un_segundo_administrador(sesion_bd):
    crear_primer_admin(sesion_bd, documento="40112233", nombres="Ana", apellidos="Quispe Rojas")

    with pytest.raises(PrimerAdminError):
        crear_primer_admin(sesion_bd, documento="40998877", nombres="Luis", apellidos="Mamani")


def test_rechaza_documento_que_no_tiene_ocho_digitos(sesion_bd):
    with pytest.raises(PrimerAdminError):
        crear_primer_admin(sesion_bd, documento="12AB", nombres="Ana", apellidos="Quispe")
