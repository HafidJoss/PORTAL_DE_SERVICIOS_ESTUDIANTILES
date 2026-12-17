# Spec: personas · Requirement: Consulta filtrable y gestión de alta/edición de cuentas por DNI (RF04, RF14, RF18, AC04)
# Spec: personas · Requirement: Restablecimiento de contraseña y bloqueo o desbloqueo de cuentas (RF14, RF18, AC04)
"""Integración de la gestión de cuentas con PostgreSQL 16 real, sesión por cookie y auditoría."""

from datetime import date

import pytest
from sqlalchemy import select

from app.core.errores import ErrorAplicacion
from app.core.ocupacion import ContextoEstudiante, registrar_contexto_escolar
from app.modules.auditoria.models import EventoAuditoria
from app.modules.identidad.service import ServicioIdentidad
from app.modules.institucion.models import AnioLectivo
from tests.conftest import crear_cliente, iniciar_sesion
from tests.fabricas import CONTRASENA_PRUEBA, crear_cuenta

pytestmark = pytest.mark.integracion

CUENTAS = "/api/v1/personas/cuentas"
IP = {"X-Forwarded-For": "181.65.22.14"}


@pytest.fixture
def directorio(sesion_bd):
    """Cuentas base: Administrador, Dirección, Secretaría, Docente y dos apoderados."""
    return {
        "admin": crear_cuenta(
            sesion_bd, rol="administrador", documento="10456723", nombres="Marco", apellidos="Ayala Sulca"
        ),
        "direccion": crear_cuenta(
            sesion_bd, rol="direccion", documento="09871245", nombres="Gloria", apellidos="Mendoza Yupanqui"
        ),
        "secretaria": crear_cuenta(
            sesion_bd, rol="secretariaAcademica", documento="40128833", nombres="Patricia", apellidos="Vílchez Sulca"
        ),
        "docente": crear_cuenta(
            sesion_bd, rol="docente", documento="41257836", nombres="Julio", apellidos="Gamboa Rojas"
        ),
        "apoderado": crear_cuenta(
            sesion_bd, rol="apoderado", documento="40871256", nombres="Rosa", apellidos="Huamán Ccori"
        ),
        "bloqueada": crear_cuenta(
            sesion_bd,
            rol="apoderado",
            documento="41522870",
            nombres="Juana",
            apellidos="Ccori Flores",
            estado="bloqueada",
        ),
    }


def _cliente_de(app_bd, documento: str):
    cliente = crear_cliente(app_bd)
    assert iniciar_sesion(cliente, documento, CONTRASENA_PRUEBA).status_code == 200
    return cliente


def test_administrador_lista_crea_edita_restablece_y_bloquea_con_auditoria(app_bd, sesion_bd, directorio):
    admin = _cliente_de(app_bd, "10456723")

    lista = admin.get(CUENTAS).json()
    assert (lista["total"], lista["activas"], lista["bloqueadas"]) == (6, 5, 1)
    filtrada = admin.get(CUENTAS, params={"q": "41522870"}).json()["cuentas"]
    assert [c["estado"] for c in filtrada] == ["bloqueada"]

    creada = admin.post(
        CUENTAS, json={"nombre": "Pedro Quispe Lapa", "dni": "48123456", "rol": "Apoderado"}, headers=IP
    )
    assert creada.status_code == 201
    assert len(creada.json()["codigo_activacion"]) == 6
    cuenta_id = creada.json()["cuenta"]["id"]
    listada = next(c for c in admin.get(CUENTAS).json()["cuentas"] if c["id"] == cuenta_id)
    assert listada["estado"] == "pendiente" and listada["codigo_activacion"] is None

    duplicada = admin.post(CUENTAS, json={"nombre": "Otro Nombre", "dni": "48123456", "rol": "Docente"})
    assert duplicada.status_code == 409

    editada = admin.patch(
        f"{CUENTAS}/{cuenta_id}", json={"nombre": "Pedro Quispe Lapa", "dni": "48123456", "rol": "Docente"}
    )
    assert editada.status_code == 200 and editada.json()["rol"] == "Docente"

    restablecida = admin.post(f"{CUENTAS}/{cuenta_id}/restablecer-codigo")
    assert restablecida.status_code == 200
    assert len(restablecida.json()["codigo_activacion"]) == 6

    assert admin.patch(f"{CUENTAS}/{cuenta_id}/estado", json={"estado": "bloqueada"}).json()["estado"] == "bloqueada"
    assert admin.patch(f"{CUENTAS}/{cuenta_id}/estado", json={"estado": "activa"}).json()["estado"] == "pendiente"

    admin_id = str(directorio["admin"].persona.id)
    assert admin.patch(f"{CUENTAS}/{admin_id}/estado", json={"estado": "bloqueada"}).status_code == 403

    eventos = list(sesion_bd.scalars(select(EventoAuditoria).where(EventoAuditoria.tipo == "Cuenta")))
    creacion = next(e for e in eventos if e.valorNuevo == {"texto": "Creada"})
    assert (creacion.usuarioNombre, creacion.rol, str(creacion.ipOrigen)) == (
        "Marco Ayala Sulca",
        "Administrador",
        "181.65.22.14",
    )
    assert creacion.usuarioId == directorio["admin"].usuario.id
    assert creacion.valorAnterior == {"texto": "—"}
    assert any(e.valorNuevo == {"texto": "Docente"} for e in eventos)
    assert any(e.valorNuevo == {"texto": "Nuevo código de activación"} for e in eventos)
    assert any(e.valorNuevo == {"texto": "Bloqueada"} for e in eventos)


def test_secretaria_gestiona_operativos_pero_no_direccion(app_bd, sesion_bd, directorio):
    secretaria = _cliente_de(app_bd, "40128833")
    docente_id = str(directorio["docente"].persona.id)

    assert secretaria.get(CUENTAS).status_code == 200
    assert (
        secretaria.post(CUENTAS, json={"nombre": "Ana Torres Lapa", "dni": "48123456", "rol": "Apoderado"}).status_code
        == 201
    )
    assert (
        secretaria.post(CUENTAS, json={"nombre": "Ana Torres Lapa", "dni": "48123457", "rol": "Dirección"}).status_code
        == 403
    )
    ascenso = secretaria.patch(
        f"{CUENTAS}/{docente_id}", json={"nombre": "Julio Gamboa Rojas", "dni": "41257836", "rol": "Dirección"}
    )
    assert ascenso.status_code == 403
    eventos = list(sesion_bd.scalars(select(EventoAuditoria).where(EventoAuditoria.tipo == "Cuenta")))
    assert not any("Dirección" in e.entidad for e in eventos)


def test_fallo_durante_mutacion_revierte_persona_y_auditoria_en_misma_peticion(
    app_bd, sesion_bd, directorio, monkeypatch
):
    admin = _cliente_de(app_bd, "10456723")
    docente_id = str(directorio["docente"].persona.id)

    def _fallar_actualizacion(*args, **kwargs):
        raise ErrorAplicacion(title="Fallo simulado", detail="Debe revertir todo", status_code=400)

    monkeypatch.setattr(ServicioIdentidad, "actualizar_cuenta", _fallar_actualizacion)

    respuesta = admin.patch(
        f"{CUENTAS}/{docente_id}",
        json={"nombre": "Julio Gamboa Cambiado", "dni": "41257836", "rol": "Docente"},
        headers=IP,
    )

    assert respuesta.status_code == 400
    assert sesion_bd.scalars(select(EventoAuditoria).where(EventoAuditoria.tipo == "Cuenta")).all() == []
    sesion_bd.refresh(directorio["docente"].persona)
    assert directorio["docente"].persona.apellidos == "Gamboa Rojas"


def test_listado_incluye_extra_de_estudiante_con_contexto_escolar(app_bd, sesion_bd, directorio):
    estudiante = crear_cuenta(
        sesion_bd,
        rol="estudiante",
        documento="72458193",
        nombres="Luis Ángel",
        apellidos="Quispe Huamán",
    )

    class _ContextoFalso:
        def contexto_estudiantes(self, sesion, estudiante_ids):
            if estudiante.estudiante.id in estudiante_ids:
                return {estudiante.estudiante.id: ContextoEstudiante(grado_seccion="4.° A", tutor="Prof. Julio Gamboa")}
            return {}

        def secciones_de_docente(self, sesion, personal_id):
            return []

    registrar_contexto_escolar(_ContextoFalso())
    try:
        admin = _cliente_de(app_bd, "10456723")
        lista = admin.get(CUENTAS, params={"rol": "Estudiante"}).json()
    finally:
        registrar_contexto_escolar(None)

    assert len(lista["cuentas"]) == 1
    assert lista["cuentas"][0]["extra"] == " · 4.° A"


def test_solo_el_administrador_restablece(app_bd, directorio):
    direccion = _cliente_de(app_bd, "09871245")
    apoderado_id = str(directorio["apoderado"].persona.id)

    assert direccion.patch(f"{CUENTAS}/{apoderado_id}/estado", json={"estado": "bloqueada"}).status_code == 200
    assert direccion.post(f"{CUENTAS}/{apoderado_id}/restablecer-codigo").status_code == 403


def test_bloquear_una_cuenta_cierra_su_sesion(app_bd, directorio):
    apoderado = _cliente_de(app_bd, "40871256")
    admin = _cliente_de(app_bd, "10456723")

    admin.patch(f"{CUENTAS}/{directorio['apoderado'].persona.id}/estado", json={"estado": "bloqueada"})

    assert apoderado.get("/api/v1/identidad/sesion").status_code == 401


@pytest.mark.parametrize("documento", ["41257836", "40871256"])
def test_roles_no_autorizados_reciben_403(app_bd, directorio, documento):
    cliente = _cliente_de(app_bd, documento)

    assert cliente.get(CUENTAS).status_code == 403
    assert (
        cliente.post(CUENTAS, json={"nombre": "Ana Torres Lapa", "dni": "49999999", "rol": "Docente"}).status_code
        == 403
    )


def test_sin_sesion_el_header_de_rol_no_concede_acceso(app_bd, directorio):
    respuesta = crear_cliente(app_bd).get(CUENTAS, headers={"X-Rol-Usuario": "Administrador"})

    assert respuesta.status_code == 401


def test_vinculos_alta_principal_baja_pertenencia_y_auditoria(app_bd, sesion_bd, directorio):
    pedro = crear_cuenta(
        sesion_bd, rol="apoderado", documento="40871301", nombres="Pedro", apellidos="Apoderado Uno"
    )
    maria = crear_cuenta(
        sesion_bd, rol="apoderado", documento="40871302", nombres="María", apellidos="Apoderada Dos"
    )
    ana = crear_cuenta(
        sesion_bd,
        rol="estudiante",
        documento="72458301",
        nombres="Ana",
        apellidos="Alumna Uno",
        codigo_siagie="05123487210301",
    )
    auxiliar = crear_cuenta(sesion_bd, rol="auxiliar", documento="20045671", nombres="Héctor", apellidos="Palomino")

    admin = _cliente_de(app_bd, "10456723")
    sin_ficha_resp = admin.post(
        CUENTAS, json={"nombre": "Berta Sin Ficha", "dni": "72458302", "rol": "Estudiante"}
    )
    sin_ficha_id = sin_ficha_resp.json()["cuenta"]["id"]

    pedro_id = str(pedro.persona.id)
    maria_id = str(maria.persona.id)
    ana_persona_id = str(ana.persona.id)
    ana_est_id = str(ana.estudiante.id)

    # Estudiante sin ficha -> 409; rol incorrecto -> 422
    assert (
        admin.post(
            f"{CUENTAS}/{pedro_id}/vinculos",
            json={"estudiante_persona_id": sin_ficha_id, "parentesco": "Padre", "es_principal": True},
        ).status_code
        == 409
    )
    assert (
        admin.post(
            f"{CUENTAS}/{ana_persona_id}/vinculos",
            json={"estudiante_persona_id": ana_persona_id, "parentesco": "Otro", "es_principal": False},
        ).status_code
        == 422
    )

    # Alta visible en GET vinculos y en hijos_vinculados de la sesión del apoderado
    r_alta = admin.post(
        f"{CUENTAS}/{pedro_id}/vinculos",
        json={"estudiante_persona_id": ana_persona_id, "parentesco": "Padre", "es_principal": True},
        headers=IP,
    )
    assert r_alta.status_code == 201
    assert len(r_alta.json()["vinculos"]) == 1
    assert r_alta.json()["vinculos"][0]["es_principal"] is True

    # Duplicado -> 409
    assert (
        admin.post(
            f"{CUENTAS}/{pedro_id}/vinculos",
            json={"estudiante_persona_id": ana_persona_id, "parentesco": "Padre", "es_principal": False},
        ).status_code
        == 409
    )

    cli_pedro = _cliente_de(app_bd, "40871301")
    sesion_pedro = cli_pedro.get("/api/v1/identidad/sesion").json()
    assert [h["estudiante_id"] for h in sesion_pedro["usuario"]["hijos_vinculados"]] == [ana_est_id]

    # Cambio de principal con María
    r_maria = admin.post(
        f"{CUENTAS}/{maria_id}/vinculos",
        json={"estudiante_persona_id": ana_persona_id, "parentesco": "Madre", "es_principal": True},
    )
    assert r_maria.status_code == 201
    assert admin.get(f"{CUENTAS}/{pedro_id}/vinculos").json()["vinculos"][0]["es_principal"] is False
    assert admin.get(f"{CUENTAS}/{maria_id}/vinculos").json()["vinculos"][0]["es_principal"] is True

    # Baja retira al menor de la sesión y provoca 403 al consultar cursos del menor
    r_baja = admin.delete(f"{CUENTAS}/{pedro_id}/vinculos/{ana_persona_id}", headers=IP)
    assert r_baja.status_code == 200
    assert r_baja.json()["vinculos"] == []

    sesion_tras_baja = cli_pedro.get("/api/v1/identidad/sesion").json()
    assert sesion_tras_baja["usuario"]["hijos_vinculados"] == []
    resp_cursos = cli_pedro.get(
        f"/api/v1/seguimiento/estudiantes/{ana_est_id}/cursos", params={"apoderado_id": pedro_id}
    )
    assert resp_cursos.status_code == 403

    # Auditoría de alta y baja (tarea 4.6)
    eventos = list(
        sesion_bd.scalars(
            select(EventoAuditoria).where(
                EventoAuditoria.tipo == "Cuenta",
                EventoAuditoria.entidad == "Vínculo Pedro Apoderado Uno – Ana Alumna Uno",
            )
        )
    )
    assert len(eventos) == 2
    cambios = {(e.valorAnterior["texto"], e.valorNuevo["texto"]) for e in eventos}
    assert cambios == {
        ("—", "Vinculado (Padre, principal)"),
        ("Vinculado", "Desvinculado"),
    }
    assert all(str(e.ipOrigen) == "181.65.22.14" for e in eventos)

    # 403 para docente, auxiliar, apoderado y estudiante
    for doc_no in ("41257836", auxiliar.documento, "40871301", "72458301"):
        cli_no = _cliente_de(app_bd, doc_no)
        assert cli_no.get(f"{CUENTAS}/{maria_id}/vinculos").status_code == 403
        assert (
            cli_no.post(
                f"{CUENTAS}/{maria_id}/vinculos",
                json={"estudiante_persona_id": ana_persona_id, "parentesco": "Tío", "es_principal": False},
            ).status_code
            == 403
        )
        assert cli_no.delete(f"{CUENTAS}/{maria_id}/vinculos/{ana_persona_id}").status_code == 403


def test_listado_cuentas_muestra_codigo_siagie_y_sin_seccion_para_estudiante_matriculado(app_bd, sesion_bd, directorio):
    sesion_bd.add(
        AnioLectivo(anio=2026, fechaInicio=date(2026, 3, 2), fechaFin=date(2026, 12, 18), vigente=True)
    )
    sesion_bd.flush()

    admin = _cliente_de(app_bd, "10456723")
    creada = admin.post(CUENTAS, json={"nombre": "Ana Alumna Uno", "dni": "72458399", "rol": "Estudiante"})
    assert creada.status_code == 201
    persona_id = creada.json()["cuenta"]["id"]

    r_mat = admin.post(
        "/api/v1/matriculas/matriculas",
        json={"persona_id": persona_id, "codigo_siagie": "05123487210399", "nivel": "Secundaria", "grado": 1},
    )
    assert r_mat.status_code == 201

    cuentas = admin.get(CUENTAS, params={"rol": "Estudiante", "q": "72458399"}).json()["cuentas"]
    assert len(cuentas) == 1
    assert cuentas[0]["codigo_siagie"] == "05123487210399"
    assert "Sin sección · 1.° de Secundaria" in cuentas[0]["extra"]
