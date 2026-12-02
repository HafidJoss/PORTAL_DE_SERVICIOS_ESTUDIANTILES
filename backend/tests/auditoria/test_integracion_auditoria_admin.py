# Spec: auditoria · Requirement: Consulta filtrable de la bitácora inalterable y exportación CSV (RF18, RF29, AC04, ADR-005)  # noqa: E501
# Spec: auditoria · Requirement: Registro atómico append-only de auditoría desde la capa de negocio (RF18, ADR-005, DA03)  # noqa: E501
"""Pruebas de contrato e integración de la bitácora de auditoría sobre PostgreSQL."""

import json
import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import Depends

from app.core.database import obtener_sesion_bd
from app.core.errores import ErrorAplicacion
from app.main import crear_app
from app.modules.auditoria.dependencies import obtener_servicio_auditoria
from app.modules.auditoria.repository import RepositorioAuditoriaBD
from app.modules.auditoria.service import ServicioAuditoria
from tests.conftest import crear_app_prueba, crear_cliente, iniciar_sesion
from tests.fabricas import CONTRASENA_PRUEBA, crear_cuenta

EVENTOS = "/api/v1/auditoria/eventos"
EXPORTAR = "/api/v1/auditoria/eventos/exportar"


@dataclass
class _FilaStub:
    id: uuid.UUID
    ocurridoEn: datetime
    usuarioId: uuid.UUID | None
    usuarioNombre: str
    rol: str
    tipo: str
    entidad: str
    entidadId: uuid.UUID | None
    valorAnterior: dict | None
    valorNuevo: dict | None
    ipOrigen: str | None


class _RepositorioMemoria:
    def __init__(self) -> None:
        self.filas: list[_FilaStub] = [
            _FilaStub(
                id=uuid.uuid4(),
                ocurridoEn=datetime(2026, 11, 12, 12, 58, 12, tzinfo=UTC),
                usuarioId=None,
                usuarioNombre="Marco Ayala",
                rol="Administrador",
                tipo="Cuenta",
                entidad="Cuenta de Ana Torres (Docente)",
                entidadId=None,
                valorAnterior=None,
                valorNuevo={"texto": "Creada"},
                ipOrigen="181.65.22.14",
            ),
            _FilaStub(
                id=uuid.uuid4(),
                ocurridoEn=datetime(2026, 11, 12, 12, 30, 0, tzinfo=UTC),
                usuarioId=None,
                usuarioNombre="Gloria Mendoza",
                rol="Dirección",
                tipo="Estado",
                entidad="II Trimestre",
                entidadId=None,
                valorAnterior={"texto": "Cierre Preliminar"},
                valorNuevo={"texto": "Cerrado"},
                ipOrigen="181.65.22.11",
            ),
        ]

    def insertar(self, **kwargs) -> _FilaStub:
        fila = _FilaStub(
            id=uuid.uuid4(),
            ocurridoEn=datetime.now(UTC),
            usuarioId=kwargs["usuario_id"],
            usuarioNombre=kwargs["usuario_nombre"],
            rol=kwargs["rol"],
            tipo=kwargs["tipo"],
            entidad=kwargs["entidad"],
            entidadId=kwargs["entidad_id"],
            valorAnterior=kwargs["valor_anterior"],
            valorNuevo=kwargs["valor_nuevo"],
            ipOrigen=kwargs["ip_origen"],
        )
        self.filas.insert(0, fila)
        return fila

    def listar(self, *, tipo: str | None = None) -> list[_FilaStub]:
        ordenadas = sorted(self.filas, key=lambda f: f.ocurridoEn, reverse=True)
        if tipo and tipo != "Todos":
            return [f for f in ordenadas if f.tipo == tipo]
        return ordenadas


def _app_sin_bd(rol: str):
    app = crear_app_prueba(rol=rol)
    servicio = ServicioAuditoria(_RepositorioMemoria())
    app.dependency_overrides[obtener_servicio_auditoria] = lambda: servicio
    return app


@pytest.mark.parametrize("rol", ["administrador", "direccion"])
def test_auditoria_permite_consulta_y_exportacion_a_administrador_y_direccion(rol):
    client = crear_cliente(_app_sin_bd(rol))

    listado = client.get(EVENTOS, params={"tipo": "Cuenta"})
    assert listado.status_code == 200
    cuerpo = listado.json()
    assert cuerpo["tipo_filtro"] == "Cuenta"
    assert cuerpo["total"] == 1
    assert cuerpo["eventos"][0]["entidad"] == "Cuenta de Ana Torres (Docente)"

    exportacion = client.get(EXPORTAR, params={"tipo": "Cuenta"})
    assert exportacion.status_code == 200
    assert exportacion.headers["content-type"].startswith("text/csv")
    assert exportacion.text.startswith("\ufeff")
    assert '"Fecha";"Hora";"Usuario";"Rol";"Evento";"Entidad";"Antes";"Después";"IP"' in exportacion.text


def test_auditoria_rechaza_422_ante_filtro_invalido():
    client = crear_cliente(_app_sin_bd("administrador"))

    r_list = client.get(EVENTOS, params={"tipo": "NoExiste"})
    r_csv = client.get(EXPORTAR, params={"tipo": "NoExiste"})

    assert r_list.status_code == 422
    assert r_list.headers["content-type"].startswith("application/problem+json")
    assert r_csv.status_code == 422


@pytest.mark.parametrize("rol", ["secretariaAcademica", "docente", "auxiliar", "apoderado", "estudiante"])
def test_auditoria_rechaza_403_para_roles_no_autorizados(rol):
    client = crear_cliente(_app_sin_bd(rol))

    r_list = client.get(EVENTOS)
    r_csv = client.get(EXPORTAR)

    assert r_list.status_code == 403
    assert r_list.headers["content-type"].startswith("application/problem+json")
    assert r_csv.status_code == 403


def test_auditoria_rechaza_401_sin_sesion():
    app = crear_app()

    def _sesion_inactiva():
        yield None

    app.dependency_overrides[obtener_sesion_bd] = _sesion_inactiva
    client = crear_cliente(app)

    assert client.get(EVENTOS).status_code == 401
    assert client.get(EXPORTAR).status_code == 401


@pytest.mark.integracion
def test_bitacora_bd_lista_filtra_persiste_y_exporta_csv_con_log(app_bd, sesion_bd, caplog):
    crear_cuenta(sesion_bd, rol="administrador", documento="10456723", nombres="Marco", apellidos="Ayala Sulca")
    crear_cuenta(sesion_bd, rol="direccion", documento="09871245", nombres="Gloria", apellidos="Mendoza Yupanqui")

    auditoria = ServicioAuditoria(RepositorioAuditoriaBD(sesion_bd))
    base = datetime(2026, 11, 12, 12, 0, tzinfo=UTC)
    ev1 = auditoria.registrar(
        tipo="Estado",
        entidad="II Trimestre",
        antes="Cierre Preliminar",
        despues="Cerrado",
        usuario="Marco Ayala Sulca",
        rol="Administrador",
        ip="181.65.22.14",
    )
    ev1.ocurridoEn = base
    ev2 = auditoria.registrar(
        tipo="Cuenta",
        entidad="Cuenta de Elena Prado Soto (Auxiliar)",
        antes=None,
        despues="Creada",
        usuario="Marco Ayala Sulca",
        rol="Administrador",
        ip="181.65.22.14",
    )
    ev2.ocurridoEn = base + timedelta(minutes=5)
    sesion_bd.flush()

    @app_bd.post("/api/v1/_prueba/mutacion-auditada")
    def _mutacion_prueba(
        fallar: bool = False,
        servicio: ServicioAuditoria = Depends(obtener_servicio_auditoria),
    ) -> dict[str, str]:
        servicio.registrar(
            tipo="Asignación",
            entidad="Matemática · 4.° A",
            antes="Sin docente",
            despues="Julio Gamboa",
            usuario="Gloria Mendoza Yupanqui",
            rol="Dirección",
            ip="181.65.22.11",
        )
        if fallar:
            raise ErrorAplicacion(title="Fallo simulado", detail="Debe revertir todo", status_code=400)
        return {"ok": "si"}

    admin = crear_cliente(app_bd)
    assert iniciar_sesion(admin, "10456723", CONTRASENA_PRUEBA).status_code == 200

    # Mutación que falla: ni el evento de auditoría queda persistido
    assert admin.post("/api/v1/_prueba/mutacion-auditada", params={"fallar": "true"}).status_code == 400
    assert admin.get(EVENTOS, params={"tipo": "Asignación"}).json()["total"] == 0

    # Mutación confirmada: se ve en vivo en la consulta de Dirección
    assert admin.post("/api/v1/_prueba/mutacion-auditada").status_code == 200

    direccion = crear_cliente(app_bd)
    assert iniciar_sesion(direccion, "09871245", CONTRASENA_PRUEBA).status_code == 200

    r_todos = direccion.get(EVENTOS)
    assert r_todos.status_code == 200
    body_todos = r_todos.json()
    assert body_todos["total"] == 3
    assert [e["tipo"] for e in body_todos["eventos"]] == ["Asignación", "Cuenta", "Estado"]

    r_cuenta = direccion.get(EVENTOS, params={"tipo": "Cuenta"})
    assert r_cuenta.status_code == 200
    assert r_cuenta.json()["total"] == 1
    assert r_cuenta.json()["eventos"][0]["entidad"] == "Cuenta de Elena Prado Soto (Auxiliar)"
    assert r_cuenta.json()["eventos"][0]["despues"] == "Creada"

    with caplog.at_level(logging.INFO, logger="portal.accesos"):
        r_csv = direccion.get(
            EXPORTAR,
            params={"tipo": "Cuenta"},
            headers={"X-Forwarded-For": "181.65.22.11"},
        )

    assert r_csv.status_code == 200
    assert "text/csv" in r_csv.headers["content-type"]
    texto = r_csv.text
    assert texto.startswith("\ufeff")
    assert '"Fecha";"Hora";"Usuario";"Rol";"Evento";"Entidad";"Antes";"Después";"IP"' in texto
    assert "Elena Prado Soto" in texto
    assert "II Trimestre" not in texto

    logs_exportacion = [
        json.loads(r.message)
        for r in caplog.records
        if r.name == "portal.accesos" and "exportacionBitacora" in r.message
    ]
    assert len(logs_exportacion) == 1
    assert logs_exportacion[0]["actor"] == "09871245"
    assert logs_exportacion[0]["rol"] == "direccion"
    assert logs_exportacion[0]["tipo"] == "Cuenta"
    assert logs_exportacion[0]["total"] == 1
    assert logs_exportacion[0]["ip"] == "181.65.22.11"
