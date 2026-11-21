# Spec: personas · Requirement: Consulta filtrable y gestión de alta/edición de cuentas por DNI (RF04, RF14, RF18, AC04)
# Spec: identidad · Requirement: Ingreso y vínculo multi-hijo del apoderado mediante DNI (RF01, RF14, AC04, DA05)
"""Integración del repositorio de personas con PostgreSQL 16 real."""

import pytest

from app.core.directorio import PerfilPersona
from app.modules.personas.repository import RepositorioPersonasBD
from app.modules.personas.service import DirectorioPersonasBD
from tests.fabricas import crear_cuenta, vincular_apoderado

pytestmark = pytest.mark.integracion


@pytest.fixture
def repositorio(sesion_bd) -> RepositorioPersonasBD:
    return RepositorioPersonasBD(sesion_bd)


def _familia(sesion_bd):
    apoderado = crear_cuenta(sesion_bd, rol="apoderado", documento="40871256", nombres="Rosa", apellidos="Huamán Ccori")
    hijo = crear_cuenta(sesion_bd, rol="estudiante", documento="72458193", nombres="Luis Ángel", apellidos="Quispe Huamán")
    hija = crear_cuenta(sesion_bd, rol="estudiante", documento="78120046", nombres="Sofía", apellidos="Quispe Huamán")
    vincular_apoderado(sesion_bd, apoderado, hijo)
    vincular_apoderado(sesion_bd, apoderado, hija)
    return apoderado, hijo, hija


def test_listar_cuentas_solo_incluye_personas_con_usuario(repositorio, sesion_bd):
    cuenta = crear_cuenta(sesion_bd, rol="docente", documento="41257836")
    repositorio.crear_persona(None, "70000000", "Sin", "Cuenta Aún")

    assert [p.id for p in repositorio.listar_cuentas()] == [cuenta.persona.id]


def test_crear_actualizar_y_buscar_persona(repositorio, sesion_bd):
    cuenta = crear_cuenta(sesion_bd, rol="apoderado", documento="40871256")

    repositorio.actualizar_persona(cuenta.persona.id, documento="40871257", nombres="Rosa", apellidos="Huamán Ccori")

    persona = repositorio.persona_de_usuario(cuenta.usuario.id)
    assert (persona.documento, persona.nombres, persona.apellidos) == ("40871257", "Rosa", "Huamán Ccori")
    assert repositorio.documento_registrado("40871257")
    assert not repositorio.documento_registrado("40871257", excluir_persona_id=persona.id)


def test_asegurar_y_desactivar_personal(repositorio, sesion_bd):
    cuenta = crear_cuenta(sesion_bd, rol="apoderado", documento="40871256")

    repositorio.asegurar_personal(cuenta.persona.id, "docente")
    assert repositorio.personal_de_persona(cuenta.persona.id).cargo == "docente"

    repositorio.asegurar_personal(cuenta.persona.id, "auxiliar")
    repositorio.desactivar_personal(cuenta.persona.id)
    personal = repositorio.personal_de_persona(cuenta.persona.id)
    assert (personal.cargo, personal.activo) == ("auxiliar", False)


def test_vinculos_apoderado_estudiantes(repositorio, sesion_bd):
    apoderado, hijo, hija = _familia(sesion_bd)

    assert repositorio.estudiantes_de_apoderado(apoderado.persona.id) == {hijo.estudiante.id, hija.estudiante.id}
    assert repositorio.contar_menores([apoderado.persona.id, hijo.persona.id]) == {apoderado.persona.id: 2, hijo.persona.id: 0}
    assert [datos.nombres for _, datos in repositorio.hijos_de_apoderado(apoderado.persona.id)] == ["Luis Ángel", "Sofía"]


def test_directorio_arma_perfiles_por_rol(sesion_bd):
    apoderado, hijo, hija = _familia(sesion_bd)
    docente = crear_cuenta(sesion_bd, rol="docente", documento="41257836", nombres="Julio", apellidos="Gamboa Rojas")
    directorio = DirectorioPersonasBD()

    perfil_apoderado = directorio.perfil_de_usuario(sesion_bd, apoderado.usuario.id)
    perfil_hijo = directorio.perfil_de_usuario(sesion_bd, hijo.usuario.id)
    perfil_docente = directorio.perfil_de_usuario(sesion_bd, docente.usuario.id)

    assert isinstance(perfil_apoderado, PerfilPersona)
    assert len(perfil_apoderado.hijos) == 2
    assert perfil_hijo.estudiante_id == hijo.estudiante.id
    assert perfil_hijo.codigo_estudiante == hijo.estudiante.codigoSiagie
    assert perfil_docente.personal_id == docente.personal.id
    assert directorio.estudiantes_de_apoderado(sesion_bd, apoderado.persona.id) == {hijo.estudiante.id, hija.estudiante.id}
