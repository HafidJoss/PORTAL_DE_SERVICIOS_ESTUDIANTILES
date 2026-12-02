# Spec: personas · Requirement: Consulta filtrable y gestión de alta/edición de cuentas por DNI (RF04, RF14, RF18, AC04)
# Spec: personas · Requirement: Restablecimiento de contraseña y bloqueo o desbloqueo de cuentas (RF14, RF18, AC04)
"""Integración de la gestión de cuentas con PostgreSQL 16 real, sesión por cookie y auditoría."""

import pytest
from sqlalchemy import select

from app.core.errores import ErrorAplicacion
from app.core.ocupacion import ContextoEstudiante, registrar_contexto_escolar
from app.modules.auditoria.models import EventoAuditoria
from app.modules.identidad.service import ServicioIdentidad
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
