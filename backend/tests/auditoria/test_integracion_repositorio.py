# Spec: auditoria · Requirement: Registro atómico append-only de auditoría desde la capa de negocio (RF18, ADR-005, DA03)  # noqa: E501
"""Integración del repositorio de auditoría con PostgreSQL 16 real."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session

from app.modules.auditoria.repository import RepositorioAuditoriaBD
from tests.conftest import ROL_APLICACION

pytestmark = pytest.mark.integracion


@pytest.fixture
def repositorio(sesion_bd: Session) -> RepositorioAuditoriaBD:
    return RepositorioAuditoriaBD(sesion_bd)


def test_insertar_y_listar_orden_inverso_y_filtro(repositorio: RepositorioAuditoriaBD, sesion_bd: Session):
    base = datetime(2026, 11, 12, 10, 0, tzinfo=UTC)
    ev1 = repositorio.insertar(
        usuario_id=uuid.uuid4(),
        usuario_nombre="Marco Ayala",
        rol="Administrador",
        tipo="Cuenta",
        entidad="Cuenta de Ana Torres (Docente)",
        entidad_id=uuid.uuid4(),
        valor_anterior=None,
        valor_nuevo={"texto": "Creada"},
        ip_origen="181.65.22.14",
    )
    ev1.ocurridoEn = base
    ev2 = repositorio.insertar(
        usuario_id=uuid.uuid4(),
        usuario_nombre="Gloria Mendoza",
        rol="Dirección",
        tipo="Estado",
        entidad="II Trimestre",
        entidad_id=None,
        valor_anterior={"texto": "Cierre Preliminar"},
        valor_nuevo={"texto": "Cerrado"},
        ip_origen=None,
    )
    ev2.ocurridoEn = base + timedelta(minutes=5)
    ev3 = repositorio.insertar(
        usuario_id=uuid.uuid4(),
        usuario_nombre="Marco Ayala",
        rol="Administrador",
        tipo="Cuenta",
        entidad="Cuenta de Luis Pérez (Auxiliar)",
        entidad_id=None,
        valor_anterior={"texto": "Activa"},
        valor_nuevo={"texto": "Bloqueada"},
        ip_origen="2001:db8::1",
    )
    ev3.ocurridoEn = base + timedelta(minutes=10)
    sesion_bd.flush()

    todos = repositorio.listar()
    assert [e.id for e in todos] == [ev3.id, ev2.id, ev1.id]
    assert [e.id for e in repositorio.listar(tipo="Todos")] == [ev3.id, ev2.id, ev1.id]

    solo_cuenta = repositorio.listar(tipo="Cuenta")
    assert [e.id for e in solo_cuenta] == [ev3.id, ev1.id]
    assert solo_cuenta[0].ipOrigen == "2001:db8::1"
    assert solo_cuenta[1].valorAnterior is None
    assert solo_cuenta[1].valorNuevo == {"texto": "Creada"}


def test_rol_aplicacion_puede_insertar_y_leer_pero_no_actualizar_ni_eliminar(
    url_bd_pruebas: str,
    motor_pruebas: sa.Engine,
):
    del motor_pruebas
    url_app = sa.make_url(url_bd_pruebas).set(username=ROL_APLICACION, password=ROL_APLICACION)
    motor_app = sa.create_engine(url_app)
    try:
        with motor_app.connect() as conexion:
            transaccion = conexion.begin()
            sesion_app = Session(bind=conexion, join_transaction_mode="create_savepoint", expire_on_commit=False)
            try:
                repo = RepositorioAuditoriaBD(sesion_app)
                evento = repo.insertar(
                    usuario_id=None,
                    usuario_nombre="Sistema",
                    rol="Seguridad",
                    tipo="Seguridad",
                    entidad="Intento de prueba append-only",
                    entidad_id=None,
                    valor_anterior=None,
                    valor_nuevo={"texto": "Registrado"},
                    ip_origen="127.0.0.1",
                )
                assert any(e.id == evento.id for e in repo.listar(tipo="Seguridad"))

                with pytest.raises(ProgrammingError):
                    with sesion_app.begin_nested():
                        sesion_app.execute(
                            sa.text('UPDATE "eventoAuditoria" SET rol = :rol WHERE id = :id'),
                            {"rol": "Alterado", "id": evento.id},
                        )

                with pytest.raises(ProgrammingError):
                    with sesion_app.begin_nested():
                        sesion_app.execute(
                            sa.text('DELETE FROM "eventoAuditoria" WHERE id = :id'),
                            {"id": evento.id},
                        )

                restantes = repo.listar(tipo="Seguridad")
                assert any(e.id == evento.id and e.rol == "Seguridad" for e in restantes)
            finally:
                sesion_app.close()
                transaccion.rollback()
    finally:
        motor_app.dispose()
