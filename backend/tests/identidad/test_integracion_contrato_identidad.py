# Spec: identidad · Requirement: Autenticación en servidor con contraseña verificada y sesión en cookie segura (RF14, AC04)  # noqa: E501
# Spec: identidad · Requirement: Bloqueo temporal por intentos fallidos de ingreso (RF14, ADR-004)
# Spec: identidad · Requirement: Renovación, vencimiento e invalidación de la sesión (RF14, ADR-004)
# Spec: identidad · Requirement: Protección anti-CSRF en operaciones autenticadas (RF14, ADR-004)
# Spec: identidad · Requirement: Activación persistente con código de un solo uso y aceptación del aviso (RF14, RF29)
# Spec: identidad · Requirement: Registro de inicios y cierres de sesión en logs estructurados (RF29, ADR-005)
"""Integración de los endpoints de identidad con PostgreSQL 16 real y cookies de sesión."""

import logging
from datetime import date

import pytest
from sqlalchemy import func, select

from app.modules.auditoria.models import EventoAuditoria
from app.modules.identidad.models import Usuario
from app.modules.institucion.models import AnioLectivo, AsignacionDocente, Asignatura, Seccion
from app.modules.matriculas.models import Matricula
from tests.conftest import crear_cliente, iniciar_sesion
from tests.fabricas import CONTRASENA_PRUEBA, crear_aviso, crear_codigo, crear_cuenta, vincular_apoderado

pytestmark = pytest.mark.integracion

LOGIN = "/api/v1/identidad/login"
SESION = "/api/v1/identidad/sesion"
LOGOUT = "/api/v1/identidad/logout"


def _cookies(respuesta) -> str:
    return " | ".join(respuesta.headers.get_list("set-cookie"))


# --- Ingreso ------------------------------------------------------------------------------------


def test_ingreso_correcto_de_apoderado_emite_cookies_y_perfil_con_hijos(app_bd, sesion_bd):
    apoderado = crear_cuenta(sesion_bd, rol="apoderado", documento="40871256", nombres="Rosa", apellidos="Huamán Ccori")
    for documento, nombres in (("72458193", "Luis Ángel"), ("78120046", "Sofía")):
        hijo = crear_cuenta(
            sesion_bd, rol="estudiante", documento=documento, nombres=nombres, apellidos="Quispe Huamán"
        )
        vincular_apoderado(sesion_bd, apoderado, hijo)
    cliente = crear_cliente(app_bd)

    respuesta = iniciar_sesion(cliente, "40871256", CONTRASENA_PRUEBA)

    assert respuesta.status_code == 200
    usuario = respuesta.json()["usuario"]
    assert usuario["rol"] == "Apoderado"
    assert usuario["apoderado_id"] == str(apoderado.persona.id)
    assert [h["nombres"] for h in usuario["hijos_vinculados"]] == ["Luis Ángel", "Sofía"]
    cookies = _cookies(respuesta)
    assert "__session=" in cookies and "HttpOnly" in cookies
    assert "csrf_token=" in cookies
    assert sesion_bd.get(Usuario, apoderado.usuario.id).ultimoAcceso is not None


def test_credenciales_incorrectas_y_dni_inexistente_responden_igual(app_bd, sesion_bd):
    crear_cuenta(sesion_bd, rol="estudiante", documento="72458193")
    cliente = crear_cliente(app_bd)

    incorrecta = cliente.post(LOGIN, json={"dni": "72458193", "contrasena": "incorrecta"})
    inexistente = cliente.post(LOGIN, json={"dni": "99999999", "contrasena": CONTRASENA_PRUEBA})

    assert incorrecta.status_code == inexistente.status_code == 401
    assert incorrecta.json()["detail"] == inexistente.json()["detail"]
    assert incorrecta.headers["content-type"].startswith("application/problem+json")
    assert "__session=" not in _cookies(incorrecta)


def test_cuenta_pendiente_recibe_401_y_bloqueada_recibe_403(app_bd, sesion_bd):
    crear_cuenta(sesion_bd, rol="docente", documento="45876102", estado="pendiente", contrasena=None)
    crear_cuenta(sesion_bd, rol="apoderado", documento="41522870", estado="bloqueada")
    cliente = crear_cliente(app_bd)

    assert cliente.post(LOGIN, json={"dni": "45876102", "contrasena": CONTRASENA_PRUEBA}).status_code == 401
    bloqueada = cliente.post(LOGIN, json={"dni": "41522870", "contrasena": CONTRASENA_PRUEBA})
    assert bloqueada.status_code == 403
    assert "Secretaría" in bloqueada.json()["detail"]


def test_login_rechaza_dni_con_formato_invalido_con_422(app_bd):
    respuesta = crear_cliente(app_bd).post(LOGIN, json={"dni": "123", "contrasena": "x"})

    assert respuesta.status_code == 422


def test_sesion_sin_cookie_o_con_token_alterado_responde_401(app_bd, sesion_bd):
    crear_cuenta(sesion_bd, rol="estudiante", documento="72458193")
    cliente = crear_cliente(app_bd)

    assert cliente.get(SESION).status_code == 401
    iniciar_sesion(cliente, "72458193", CONTRASENA_PRUEBA)
    token = cliente.cookies.get("__session")
    assert token
    alterado = crear_cliente(app_bd)
    alterado.cookies.set("__session", token[:-2] + "xx")
    assert alterado.get(SESION).status_code == 401


def test_perfiles_de_docente_y_administrador(app_bd, sesion_bd):
    docente = crear_cuenta(sesion_bd, rol="docente", documento="41257836", nombres="Julio", apellidos="Gamboa Rojas")
    crear_cuenta(sesion_bd, rol="administrador", documento="10456723", nombres="Marco", apellidos="Ayala Sulca")

    perfil_docente = iniciar_sesion(crear_cliente(app_bd), "41257836", CONTRASENA_PRUEBA).json()["usuario"]
    perfil_admin = iniciar_sesion(crear_cliente(app_bd), "10456723", CONTRASENA_PRUEBA).json()["usuario"]

    assert perfil_docente["rol"] == "Docente"
    assert perfil_docente["docente_id"] == str(docente.personal.id)
    assert (perfil_admin["rol"], perfil_admin["institucion"], perfil_admin["alcance"]) == (
        "Administrador",
        "G.U.E. Mariscal Cáceres",
        "Primaria y Secundaria",
    )


# --- Intentos fallidos --------------------------------------------------------------------------


def test_quinto_intento_fallido_bloquea_temporalmente_con_429(app_bd, sesion_bd):
    crear_cuenta(sesion_bd, rol="estudiante", documento="72458193")
    cliente = crear_cliente(app_bd)

    respuestas = [
        cliente.post(LOGIN, json={"dni": "72458193", "contrasena": "incorrecta"}).status_code for _ in range(5)
    ]
    despues = cliente.post(LOGIN, json={"dni": "72458193", "contrasena": CONTRASENA_PRUEBA})

    assert respuestas == [401] * 5
    assert despues.status_code == 429


# --- Sesión: invalidación, CSRF y cambio de contraseña --------------------------------------------


def test_cerrar_sesion_invalida_las_demas_sesiones_y_exige_csrf(app_bd, sesion_bd):
    crear_cuenta(sesion_bd, rol="estudiante", documento="72458193")
    primera, segunda = crear_cliente(app_bd), crear_cliente(app_bd)
    iniciar_sesion(primera, "72458193", CONTRASENA_PRUEBA)
    iniciar_sesion(segunda, "72458193", CONTRASENA_PRUEBA)

    sin_csrf = primera.post(LOGOUT, headers={"X-CSRF-Token": ""})
    assert sin_csrf.status_code == 403
    assert primera.get(SESION).status_code == 200

    cierre = primera.post(LOGOUT)
    assert cierre.status_code == 200
    assert "__session=" in _cookies(cierre)
    assert segunda.get(SESION).status_code == 401


def test_cambiar_contrasena_exige_la_actual_e_invalida_las_otras_sesiones(app_bd, sesion_bd):
    crear_cuenta(sesion_bd, rol="estudiante", documento="72458193")
    actual, otra = crear_cliente(app_bd), crear_cliente(app_bd)
    iniciar_sesion(otra, "72458193", CONTRASENA_PRUEBA)
    iniciar_sesion(actual, "72458193", CONTRASENA_PRUEBA)
    ruta = "/api/v1/identidad/cambiar-contrasena"

    incorrecta = actual.post(ruta, json={"contrasena_actual": "incorrecta", "nueva_contrasena": "NuevaClave2026"})
    correcta = actual.post(ruta, json={"contrasena_actual": CONTRASENA_PRUEBA, "nueva_contrasena": "NuevaClave2026"})

    assert incorrecta.status_code == 422
    assert correcta.status_code == 200
    assert actual.get(SESION).status_code == 200
    assert otra.get(SESION).status_code == 401
    assert (
        crear_cliente(app_bd).post(LOGIN, json={"dni": "72458193", "contrasena": CONTRASENA_PRUEBA}).status_code == 401
    )
    assert iniciar_sesion(crear_cliente(app_bd), "72458193", "NuevaClave2026").status_code == 200


# --- Activación y aviso --------------------------------------------------------------------------


def test_activacion_con_codigo_vigente_habilita_el_ingreso_y_el_codigo_no_se_reutiliza(app_bd, sesion_bd):
    aviso = crear_aviso(sesion_bd)
    cuenta = crear_cuenta(sesion_bd, rol="docente", documento="45876102", estado="pendiente", contrasena=None)
    crear_codigo(sesion_bd, cuenta.usuario, "K7M2QX")
    cliente = crear_cliente(app_bd)
    datos = {
        "dni": "45876102",
        "codigo_activacion": "K7M2QX",
        "nueva_contrasena": "ClaveNueva2026",
        "acepta_privacidad": True,
    }

    activacion = cliente.post("/api/v1/identidad/activar", json=datos)

    assert activacion.status_code == 200
    assert activacion.json()["activada"] is True
    assert sesion_bd.get(Usuario, cuenta.usuario.id).avisoAceptadoId == aviso.id
    assert iniciar_sesion(crear_cliente(app_bd), "45876102", "ClaveNueva2026").status_code == 200
    assert cliente.post("/api/v1/identidad/activar", json=datos).status_code == 422


def test_activacion_con_codigo_incorrecto_responde_422(app_bd, sesion_bd):
    crear_aviso(sesion_bd)
    cuenta = crear_cuenta(sesion_bd, rol="docente", documento="45876102", estado="pendiente", contrasena=None)
    crear_codigo(sesion_bd, cuenta.usuario, "K7M2QX")

    respuesta = crear_cliente(app_bd).post(
        "/api/v1/identidad/activar",
        json={
            "dni": "45876102",
            "codigo_activacion": "ZZZZZZ",
            "nueva_contrasena": "ClaveNueva2026",
            "acepta_privacidad": True,
        },
    )

    assert respuesta.status_code == 422
    assert sesion_bd.get(Usuario, cuenta.usuario.id).estado == "pendiente"


def test_aviso_de_privacidad_vigente_desde_la_base(app_bd, sesion_bd):
    crear_aviso(sesion_bd, "2026.1")

    respuesta = crear_cliente(app_bd).get("/api/v1/identidad/aviso-privacidad")

    assert respuesta.status_code == 200
    assert respuesta.json()["version"] == "2026.1"


# --- Log de accesos -----------------------------------------------------------------------------


def test_ingreso_fallido_va_al_log_de_accesos_y_no_a_la_bitacora(app_bd, sesion_bd, caplog):
    crear_cuenta(sesion_bd, rol="estudiante", documento="72458193")
    eventos_antes = sesion_bd.scalar(select(func.count()).select_from(EventoAuditoria)) or 0

    with caplog.at_level(logging.INFO, logger="portal.accesos"):
        crear_cliente(app_bd).post(
            LOGIN, json={"dni": "72458193", "contrasena": "incorrecta"}, headers={"X-Forwarded-For": "181.65.22.14"}
        )

    assert any(
        '"evento": "inicioFallido"' in r.getMessage() and "181.65.22.14" in r.getMessage() for r in caplog.records
    )
    assert (sesion_bd.scalar(select(func.count()).select_from(EventoAuditoria)) or 0) == eventos_antes


def test_sesion_enriquece_grado_seccion_tutor_y_secciones_a_cargo(app_bd, sesion_bd):
    docente = crear_cuenta(sesion_bd, rol="docente", documento="41257836", nombres="Julio", apellidos="Gamboa Rojas")
    apoderado = crear_cuenta(sesion_bd, rol="apoderado", documento="40871256", nombres="Rosa", apellidos="Huamán Ccori")
    estudiante = crear_cuenta(
        sesion_bd,
        rol="estudiante",
        documento="72458193",
        nombres="Luis Ángel",
        apellidos="Quispe Huamán",
        codigo_siagie="05123487210042",
    )
    vincular_apoderado(sesion_bd, apoderado, estudiante)

    anio = AnioLectivo(anio=2026, fechaInicio=date(2026, 3, 1), fechaFin=date(2026, 12, 20), vigente=True)
    sesion_bd.add(anio)
    sesion_bd.flush()

    seccion = Seccion(anioLectivoId=anio.id, nivel="secundaria", grado=3, letra="B", tutorId=docente.personal.id)
    area = Asignatura(nombre="Matemática", nivel="secundaria")
    sesion_bd.add_all([seccion, area])
    sesion_bd.flush()

    sesion_bd.add(AsignacionDocente(seccionId=seccion.id, asignaturaId=area.id, titularId=docente.personal.id))
    sesion_bd.add(
        Matricula(
            estudianteId=estudiante.estudiante.id,
            anioLectivoId=anio.id,
            seccionId=seccion.id,
            nivel="secundaria",
            grado=3,
        )
    )
    sesion_bd.flush()

    cliente = crear_cliente(app_bd)
    perfil_est = iniciar_sesion(cliente, "72458193", CONTRASENA_PRUEBA).json()["usuario"]
    assert perfil_est["grado_seccion"] == "3.° B"
    assert perfil_est["tutor"] == "Julio Gamboa Rojas"

    perfil_apo = iniciar_sesion(crear_cliente(app_bd), "40871256", CONTRASENA_PRUEBA).json()["usuario"]
    assert perfil_apo["hijos_vinculados"][0]["grado_seccion"] == "3.° B"
    assert perfil_apo["hijos_vinculados"][0]["tutor"] == "Julio Gamboa Rojas"

    perfil_doc = iniciar_sesion(crear_cliente(app_bd), "41257836", CONTRASENA_PRUEBA).json()["usuario"]
    assert perfil_doc["secciones_a_cargo"] == ["3.° B"]
