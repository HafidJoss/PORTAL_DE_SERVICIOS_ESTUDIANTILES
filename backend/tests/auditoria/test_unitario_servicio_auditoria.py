# Spec: auditoria · Requirement: Consulta filtrable de la bitácora inalterable y exportación CSV (RF18, RF29, AC04, ADR-005)  # noqa: E501
# Spec: auditoria · Requirement: Registro atómico append-only de auditoría desde la capa de negocio (RF18, ADR-005, DA03)  # noqa: E501
"""Pruebas unitarias de ServicioAuditoria con repositorio en memoria."""

import json
import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import pytest

from app.modules.auditoria.exceptions import (
    FiltroAuditoriaInvalidoError,
    PermisoAuditoriaDenegadoError,
)
from app.modules.auditoria.service import ServicioAuditoria
from app.modules.identidad.service import UsuarioAutenticado


@dataclass
class _FilaEvento:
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


class _RepositorioAuditoriaFalso:
    def __init__(self) -> None:
        self.filas: list[_FilaEvento] = []
        self._base = datetime(2026, 11, 12, 12, 0, 0, tzinfo=UTC)

    def insertar(
        self,
        *,
        usuario_id: uuid.UUID | None,
        usuario_nombre: str,
        rol: str,
        tipo: str,
        entidad: str,
        entidad_id: uuid.UUID | None,
        valor_anterior: dict | None,
        valor_nuevo: dict | None,
        ip_origen: str | None,
    ) -> _FilaEvento:
        fila = _FilaEvento(
            id=uuid.uuid4(),
            ocurridoEn=self._base + timedelta(minutes=len(self.filas)),
            usuarioId=usuario_id,
            usuarioNombre=usuario_nombre,
            rol=rol,
            tipo=tipo,
            entidad=entidad,
            entidadId=entidad_id,
            valorAnterior=valor_anterior,
            valorNuevo=valor_nuevo,
            ipOrigen=ip_origen,
        )
        self.filas.append(fila)
        return fila

    def listar(self, *, tipo: str | None = None) -> list[_FilaEvento]:
        ordenadas = sorted(self.filas, key=lambda f: (f.ocurridoEn, f.id), reverse=True)
        if tipo and tipo != "Todos":
            return [f for f in ordenadas if f.tipo == tipo]
        return ordenadas


def _actor(rol: str = "administrador", documento: str = "10456723") -> UsuarioAutenticado:
    return UsuarioAutenticado(
        id=uuid.uuid4(),
        rol=rol,
        documento=documento,
        version_sesion=0,
        inicio_sesion=datetime(2026, 11, 12, 12, 0, tzinfo=UTC),
        csrf="csrf-prueba",
    )


def test_registrar_normaliza_ip_y_empaqueta_jsonb():
    repo = _RepositorioAuditoriaFalso()
    servicio = ServicioAuditoria(repo)
    uid = uuid.uuid4()
    eid = uuid.uuid4()

    primero = servicio.registrar(
        tipo="Cuenta",
        entidad="Cuenta de Ana Torres (Docente)",
        antes=None,
        despues="Creada",
        usuario="Marco Ayala",
        rol="Administrador",
        ip=" 181.65.22.14 ",
        usuario_id=uid,
        entidad_id=eid,
    )
    segundo = servicio.registrar(
        tipo="Estado",
        entidad="II Trimestre",
        antes="Cierre Preliminar",
        despues="Cerrado",
        usuario="Gloria Mendoza",
        rol="Dirección",
        ip="testclient",
    )

    assert primero.usuarioId == uid
    assert primero.entidadId == eid
    assert primero.valorAnterior is None
    assert primero.valorNuevo == {"texto": "Creada"}
    assert primero.ipOrigen == "181.65.22.14"

    assert segundo.valorAnterior == {"texto": "Cierre Preliminar"}
    assert segundo.valorNuevo == {"texto": "Cerrado"}
    assert segundo.ipOrigen is None


def test_listar_ordena_inverso_filtra_y_transforma_ip_nula():
    repo = _RepositorioAuditoriaFalso()
    servicio = ServicioAuditoria(repo)
    servicio.registrar(
        tipo="Cuenta",
        entidad="Cuenta de Ana Torres",
        antes=None,
        despues="Creada",
        usuario="Marco Ayala",
        rol="Administrador",
        ip="181.65.22.14",
    )
    servicio.registrar(
        tipo="Estado",
        entidad="III Trimestre",
        antes="Aperturado",
        despues="En Evaluación",
        usuario="Marco Ayala",
        rol="Administrador",
        ip="desconocida",
    )

    todos = servicio.listar(_actor("direccion"))
    assert todos.tipo_filtro == "Todos"
    assert todos.total == 2
    assert [e.tipo for e in todos.eventos] == ["Estado", "Cuenta"]
    assert todos.eventos[0].ip == "—"
    assert todos.eventos[1].antes == "—"
    assert todos.eventos[1].despues == "Creada"
    assert todos.eventos[1].fecha == "12 nov 2026"
    assert todos.eventos[1].hora == "07:00:00"

    solo_cuenta = servicio.listar(None, tipo=" Cuenta ")
    assert solo_cuenta.tipo_filtro == "Cuenta"
    assert solo_cuenta.total == 1
    assert solo_cuenta.eventos[0].entidad == "Cuenta de Ana Torres"


@pytest.mark.parametrize("rol", ["secretariaAcademica", "docente", "auxiliar", "apoderado", "estudiante"])
def test_listar_y_exportar_rechazan_roles_no_autorizados(rol):
    servicio = ServicioAuditoria(_RepositorioAuditoriaFalso())
    actor = _actor(rol)

    with pytest.raises(PermisoAuditoriaDenegadoError):
        servicio.listar(actor)
    with pytest.raises(PermisoAuditoriaDenegadoError):
        servicio.exportar_csv(actor)


def test_listar_rechaza_filtro_invalido():
    servicio = ServicioAuditoria(_RepositorioAuditoriaFalso())
    with pytest.raises(FiltroAuditoriaInvalidoError):
        servicio.listar(_actor("administrador"), tipo="Inexistente")


def test_exportar_csv_genera_bytes_utf8_bom_y_emite_log_portal_accesos(caplog):
    repo = _RepositorioAuditoriaFalso()
    ahora = datetime(2026, 11, 12, 13, 15, 0, tzinfo=UTC)
    servicio = ServicioAuditoria(repo, reloj=lambda: ahora)
    servicio.registrar(
        tipo="Cuenta",
        entidad="Cuenta de Pedro Quispe",
        antes=None,
        despues="Creada",
        usuario="Marco Ayala",
        rol="Administrador",
        ip="181.65.22.14",
    )
    servicio.registrar(
        tipo="Sesión",
        entidad="Inicio de sesión",
        antes=None,
        despues="Correcto",
        usuario="Marco Ayala",
        rol="Administrador",
        ip="181.65.22.14",
    )

    with caplog.at_level(logging.INFO, logger="portal.accesos"):
        contenido = servicio.exportar_csv(_actor("administrador", "10456723"), tipo="Cuenta", ip="181.65.22.14")

    texto = contenido.decode("utf-8")
    assert texto.startswith("\ufeff")
    lineas = texto.lstrip("\ufeff").split("\r\n")
    assert len(lineas) == 2
    assert "Cuenta de Pedro Quispe" in lineas[1]
    assert "Inicio de sesión" not in texto

    registros = [json.loads(r.message) for r in caplog.records if r.name == "portal.accesos"]
    assert len(registros) == 1
    assert registros[0] == {
        "evento": "exportacionBitacora",
        "actor": "10456723",
        "rol": "administrador",
        "tipo": "Cuenta",
        "total": 1,
        "ip": "181.65.22.14",
        "fecha": ahora.isoformat(),
    }
