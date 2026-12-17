# Spec: personas · Requirement: Consulta filtrable y gestión de alta/edición de cuentas por DNI (RF04, RF14, RF18, AC04)
# Spec: identidad · Requirement: Ingreso y vínculo multi-hijo del apoderado mediante DNI (RF01, RF14, AC04, DA05)
"""Integración del repositorio de personas con PostgreSQL 16 real."""

import pytest

from app.core.directorio import PerfilPersona, PersonalActivo, ResumenCuentasDirectorio
from app.modules.identidad.repository import RepositorioIdentidadBD
from app.modules.identidad.service import ServicioIdentidad
from app.modules.personas.exceptions import FichaEstudianteConflictoError, VinculoConflictoError
from app.modules.personas.models import VinculoApoderado
from app.modules.personas.repository import RepositorioPersonasBD
from app.modules.personas.service import DirectorioPersonasBD, crear_servicio_personas_lectura
from tests.fabricas import crear_cuenta, vincular_apoderado

pytestmark = pytest.mark.integracion


@pytest.fixture
def repositorio(sesion_bd) -> RepositorioPersonasBD:
    return RepositorioPersonasBD(sesion_bd)


def _familia(sesion_bd):
    apoderado = crear_cuenta(sesion_bd, rol="apoderado", documento="40871256", nombres="Rosa", apellidos="Huamán Ccori")
    hijo = crear_cuenta(
        sesion_bd, rol="estudiante", documento="72458193", nombres="Luis Ángel", apellidos="Quispe Huamán"
    )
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
    assert repositorio.contar_menores([apoderado.persona.id, hijo.persona.id]) == {
        apoderado.persona.id: 2,
        hijo.persona.id: 0,
    }
    assert [datos.nombres for _, datos in repositorio.hijos_de_apoderado(apoderado.persona.id)] == [
        "Luis Ángel",
        "Sofía",
    ]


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
    assert directorio.estudiantes_de_apoderado(sesion_bd, apoderado.persona.id) == {
        hijo.estudiante.id,
        hija.estudiante.id,
    }


def test_listar_personal_activo_filtra_por_cargo_y_excluye_inactivos(repositorio, sesion_bd):
    docente_z = crear_cuenta(sesion_bd, rol="docente", documento="41257836", nombres="Carlos", apellidos="Zúñiga")
    docente_a = crear_cuenta(sesion_bd, rol="docente", documento="41257837", nombres="Ana", apellidos="Alarcón")
    auxiliar = crear_cuenta(sesion_bd, rol="auxiliar", documento="41257838", nombres="Elena", apellidos="Prado")
    inactivo = crear_cuenta(sesion_bd, rol="docente", documento="41257839", nombres="Luis", apellidos="Becerra")
    repositorio.desactivar_personal(inactivo.persona.id)

    todos = repositorio.listar_personal_activo()
    assert [p.documento for _, p in todos] == [
        docente_a.documento,
        auxiliar.documento,
        docente_z.documento,
    ]

    docentes = repositorio.listar_personal_activo(cargos=("docente",))
    assert [p.documento for _, p in docentes] == [docente_a.documento, docente_z.documento]

    directorio = DirectorioPersonasBD()
    activos_dir = directorio.listar_personal_activo(sesion_bd, cargos=("docente",))
    assert activos_dir == [
        PersonalActivo(
            personal_id=docente_a.personal.id,
            persona_id=docente_a.persona.id,
            nombre_completo="Ana Alarcón",
            cargo="docente",
            documento="41257837",
            estado_cuenta="activa",
        ),
        PersonalActivo(
            personal_id=docente_z.personal.id,
            persona_id=docente_z.persona.id,
            nombre_completo="Carlos Zúñiga",
            cargo="docente",
            documento="41257836",
            estado_cuenta="activa",
        ),
    ]


def test_obtener_estudiantes_de_personas(repositorio, sesion_bd):
    _, hijo, hija = _familia(sesion_bd)
    docente = crear_cuenta(sesion_bd, rol="docente", documento="41257836")

    assert repositorio.obtener_estudiantes_de_personas([]) == {}
    mapa = repositorio.obtener_estudiantes_de_personas([hijo.persona.id, hija.persona.id, docente.persona.id])
    assert set(mapa) == {hijo.persona.id, hija.persona.id}
    assert mapa[hijo.persona.id].id == hijo.estudiante.id
    assert mapa[hija.persona.id].id == hija.estudiante.id


def test_obtener_datos_estudiantes_prioriza_apoderado_principal_y_resuelve_sin_vinculo(repositorio, sesion_bd):
    apo_secundario = crear_cuenta(sesion_bd, rol="apoderado", documento="40871251", nombres="Pedro", apellidos="Quispe")
    apo_principal = crear_cuenta(sesion_bd, rol="apoderado", documento="40871252", nombres="Rosa", apellidos="Huamán")
    est_con_principal = crear_cuenta(
        sesion_bd, rol="estudiante", documento="72458191", nombres="Luis", apellidos="Quispe"
    )
    est_sin_principal = crear_cuenta(
        sesion_bd, rol="estudiante", documento="72458192", nombres="Sofía", apellidos="Quispe"
    )
    est_sin_apoderado = crear_cuenta(
        sesion_bd, rol="estudiante", documento="72458193", nombres="Mateo", apellidos="Rojas"
    )

    sesion_bd.add(
        VinculoApoderado(
            apoderadoId=apo_secundario.persona.id,
            estudianteId=est_con_principal.estudiante.id,
            esPrincipal=False,
        )
    )
    sesion_bd.flush()
    sesion_bd.add(
        VinculoApoderado(
            apoderadoId=apo_principal.persona.id,
            estudianteId=est_con_principal.estudiante.id,
            esPrincipal=True,
        )
    )
    sesion_bd.add(
        VinculoApoderado(
            apoderadoId=apo_secundario.persona.id,
            estudianteId=est_sin_principal.estudiante.id,
            esPrincipal=False,
        )
    )
    sesion_bd.flush()

    assert repositorio.obtener_datos_estudiantes([]) == []
    filas = repositorio.obtener_datos_estudiantes(
        [est_con_principal.estudiante.id, est_sin_principal.estudiante.id, est_sin_apoderado.estudiante.id]
    )
    por_est = {est.id: apoderado for est, _, apoderado in filas}
    assert por_est == {
        est_con_principal.estudiante.id: "Rosa Huamán",
        est_sin_principal.estudiante.id: "Pedro Quispe",
        est_sin_apoderado.estudiante.id: "Sin apoderado vinculado",
    }


def test_directorio_resumen_estados_cuentas_con_proveedor_identidad(sesion_bd):
    crear_cuenta(sesion_bd, rol="docente", documento="41257836", estado="activa")
    crear_cuenta(sesion_bd, rol="apoderado", documento="40871256", estado="pendiente", contrasena=None)
    crear_cuenta(sesion_bd, rol="apoderado", documento="41522870", estado="bloqueada")
    RepositorioPersonasBD(sesion_bd).crear_persona(None, "70000000", "Sin", "Cuenta Aún")

    directorio = DirectorioPersonasBD(lambda sesion: ServicioIdentidad(RepositorioIdentidadBD(sesion)))
    resumen = directorio.resumen_estados_cuentas(sesion_bd)

    assert resumen == ResumenCuentasDirectorio(activas=1, pendientes=1, bloqueadas=1)


def test_crear_servicio_personas_lectura_consulta_datos_estudiantes(sesion_bd):
    _, hijo, _ = _familia(sesion_bd)
    servicio = crear_servicio_personas_lectura(sesion_bd)

    datos = servicio.datos_estudiantes([hijo.estudiante.id])

    assert datos[hijo.estudiante.id].nombre_completo == "Luis Ángel Quispe Huamán"
    assert datos[hijo.estudiante.id].documento == "72458193"
    assert datos[hijo.estudiante.id].apoderado_principal == "Rosa Huamán Ccori"


def test_repositorio_rechaza_codigo_siagie_y_vinculo_duplicados_y_refleja_alta_baja(repositorio, sesion_bd):
    apoderado = crear_cuenta(
        sesion_bd, rol="apoderado", documento="40871290", nombres="Pedro", apellidos="Apoderado Uno"
    )
    p_a = repositorio.crear_persona(None, "72458201", "Ana", "Alumna Uno")
    p_b = repositorio.crear_persona(None, "72458202", "Berta", "Alumna Dos")

    ficha_a = repositorio.crear_estudiante(p_a.id, "05123487210301")
    assert repositorio.estudiante_por_persona(p_a.id).id == ficha_a.id
    assert repositorio.estudiante_por_codigo("05123487210301").id == ficha_a.id

    # Código SIAGIE duplicado rechazado por PostgreSQL y traducido a 409
    with pytest.raises(FichaEstudianteConflictoError):
        repositorio.crear_estudiante(p_b.id, "05123487210301")

    # Alta de vínculo y reflejo inmediato en estudiantes_de_apoderado
    repositorio.crear_vinculo(apoderado.persona.id, ficha_a.id, parentesco="Padre", es_principal=True)
    assert ficha_a.id in repositorio.estudiantes_de_apoderado(apoderado.persona.id)
    assert len(repositorio.listar_vinculos_de_apoderado(apoderado.persona.id)) == 1

    # Vínculo duplicado rechazado por ixVinculoApoderado y traducido a 409
    with pytest.raises(VinculoConflictoError):
        repositorio.crear_vinculo(apoderado.persona.id, ficha_a.id, parentesco="Padre", es_principal=False)

    # Desmarcar principal
    repositorio.desmarcar_principales(ficha_a.id)
    assert repositorio.obtener_vinculo(apoderado.persona.id, ficha_a.id).esPrincipal is False

    # Baja de vínculo y reflejo inmediato en estudiantes_de_apoderado
    assert repositorio.eliminar_vinculo(apoderado.persona.id, ficha_a.id) is True
    assert ficha_a.id not in repositorio.estudiantes_de_apoderado(apoderado.persona.id)
