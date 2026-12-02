# Spec: institucion · Requirement: Tablero operativo de inicio del Administrador y ciclo de vida de trimestres (RF05, RF18, RF27, RF30, RF31)  # noqa: E501
# Spec: institucion · Requirement: Permisos de Dirección para publicación de libretas y reapertura excepcional (RF27, RF30, RF18, AC04)  # noqa: E501
"""Pruebas de contrato e integración del tablero, solicitudes y trimestres sobre PostgreSQL."""

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import select

from app.core.database import obtener_sesion_bd
from app.core.directorio import PerfilPersona, PersonalActivo, ResumenCuentasDirectorio
from app.main import crear_app
from app.modules.auditoria.models import EventoAuditoria
from app.modules.auditoria.service import ServicioAuditoria
from app.modules.institucion.dependencies import obtener_servicio_institucion
from app.modules.institucion.models import AnioLectivo, Seccion, SolicitudOperativa, Trimestre
from app.modules.institucion.service import ServicioInstitucion
from tests.conftest import crear_app_prueba, crear_cliente, iniciar_sesion
from tests.fabricas import CONTRASENA_PRUEBA, crear_cuenta

TABLERO = "/api/v1/institucion/tablero-admin"
TRIMESTRES = "/api/v1/institucion/trimestres"
IP = {"X-Forwarded-For": "181.65.22.14"}


@dataclass
class _AnioMem:
    id: uuid.UUID
    anio: int
    fechaInicio: date
    fechaFin: date
    vigente: bool = True


@dataclass
class _TrimestreMem:
    id: uuid.UUID
    anioLectivoId: uuid.UUID
    numero: int
    nombre: str
    fechaInicio: date
    fechaFin: date
    estado: str
    libretaPublicada: bool = False
    libretaPublicadaEn: datetime | None = None
    reabierto: bool = False
    motivoReapertura: str | None = None
    documentoUgel: str | None = None
    version: int = 1


@dataclass
class _SeccionMem:
    id: uuid.UUID
    anioLectivoId: uuid.UUID
    nivel: str
    grado: int
    letra: str
    tutorId: uuid.UUID | None = None
    auxiliarId: uuid.UUID | None = None


@dataclass
class _SolicitudMem:
    id: uuid.UUID
    tipo: str
    remitenteId: uuid.UUID | None
    remitenteNombre: str
    asunto: str
    detalle: str
    rutaDestino: str | None
    creadoEn: datetime
    leida: bool = False
    atendida: bool = False
    atendidaEn: datetime | None = None
    atendidaPorId: uuid.UUID | None = None


class _RepoAuditoriaMem:
    def __init__(self) -> None:
        self.eventos: list[dict[str, Any]] = []

    def insertar(self, **kwargs: Any) -> dict[str, Any]:
        self.eventos.insert(0, kwargs)
        return kwargs

    def listar(self, *, tipo: str | None = None) -> list[Any]:
        return [e for e in self.eventos if tipo in (None, "Todos") or e["tipo"] == tipo]


class _DirectorioMem:
    def perfil_de_usuario(self, sesion: Any, usuario_id: uuid.UUID) -> PerfilPersona | None:
        return PerfilPersona(persona_id=uuid.uuid4(), nombres="Marco", apellidos="Ayala Sulca")

    def estudiantes_de_apoderado(self, sesion: Any, apoderado_id: uuid.UUID) -> set[uuid.UUID]:
        return set()

    def listar_personal_activo(self, sesion: Any, cargos: tuple[str, ...] | None = None) -> list[PersonalActivo]:
        return []

    def resumen_estados_cuentas(self, sesion: Any) -> ResumenCuentasDirectorio:
        return ResumenCuentasDirectorio(activas=10, pendientes=4, bloqueadas=1)


class _OcupacionMem:
    def contar_en_seccion(self, sesion: Any, seccion_id: uuid.UUID) -> int:
        return 0

    def contar_por_secciones(self, sesion: Any, seccion_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
        return {sid: 0 for sid in seccion_ids}


class _RepoInstitucionMem:
    def __init__(self) -> None:
        self.anio = _AnioMem(uuid.uuid4(), 2026, date(2026, 3, 9), date(2026, 12, 18), True)
        self.trimestres = [
            _TrimestreMem(
                uuid.uuid4(), self.anio.id, 1, "I Trimestre", date(2026, 3, 9), date(2026, 5, 29), "cerrado", True
            ),
            _TrimestreMem(
                uuid.uuid4(), self.anio.id, 2, "II Trimestre", date(2026, 6, 1), date(2026, 8, 28), "cerrado", True
            ),
            _TrimestreMem(
                uuid.uuid4(),
                self.anio.id,
                3,
                "III Trimestre",
                date(2026, 9, 14),
                date(2026, 12, 18),
                "enEvaluacion",
                False,
            ),
        ]
        self.secciones = [_SeccionMem(uuid.uuid4(), self.anio.id, "secundaria", 3, "B") for _ in range(4)]
        base = datetime(2026, 11, 12, 10, 0, tzinfo=UTC)
        self.solicitudes = [
            _SolicitudMem(
                id=uuid.UUID(f"00000000-0000-0000-0000-00000000000{i}"),
                tipo="cuenta",
                remitenteId=None,
                remitenteNombre="Secretaría Académica",
                asunto=f"Solicitud {i}",
                detalle=f"Detalle {i}",
                rutaDestino="/cuentas",
                creadoEn=base + timedelta(minutes=i),
            )
            for i in range(1, 6)
        ]

    def obtener_anio_vigente(self):
        return self.anio

    def listar_trimestres(self, anio_lectivo_id: uuid.UUID):
        return list(self.trimestres)

    def obtener_trimestre_por_numero(self, anio_lectivo_id: uuid.UUID, numero: int):
        return next((t for t in self.trimestres if t.numero == numero), None)

    def actualizar_trimestre_optimista(self, trimestre_id: uuid.UUID, version_esperada: int, **campos: Any):
        t = next((x for x in self.trimestres if x.id == trimestre_id and x.version == version_esperada), None)
        if t is None:
            return None
        for k, v in campos.items():
            setattr(t, k, v)
        t.version += 1
        return t

    def listar_solicitudes(self):
        return sorted(self.solicitudes, key=lambda s: (s.atendida, -s.creadoEn.timestamp()))

    def obtener_solicitud(self, solicitud_id: uuid.UUID):
        return next((s for s in self.solicitudes if s.id == solicitud_id), None)

    def marcar_solicitud_atendida(self, solicitud_id: uuid.UUID, *, atendida_por_id, atendida_en):
        s = self.obtener_solicitud(solicitud_id)
        if s is None:
            return None
        s.atendida = True
        s.leida = False
        s.atendidaEn = atendida_en
        s.atendidaPorId = atendida_por_id
        return s

    def listar_secciones(self, anio_lectivo_id: uuid.UUID, *, nivel=None, grado=None):
        return list(self.secciones)


def _preparar_cliente_sin_bd(rol: str = "administrador"):
    repo = _RepoInstitucionMem()
    repo_aud = _RepoAuditoriaMem()
    servicio = ServicioInstitucion(
        repo,
        auditoria=ServicioAuditoria(repo_aud),
        directorio=_DirectorioMem(),
        ocupacion=_OcupacionMem(),
        reloj=lambda: datetime(2026, 11, 12, 13, 0, tzinfo=UTC),
    )
    app = crear_app_prueba(rol=rol)
    app.dependency_overrides[obtener_servicio_institucion] = lambda: servicio
    return crear_cliente(app), repo, repo_aud


def test_tablero_admin_devuelve_kpis_solicitudes_avance_y_trimestre() -> None:
    client, _, _ = _preparar_cliente_sin_bd()

    resp = client.get(TABLERO)

    assert resp.status_code == 200
    body = resp.json()
    assert body["anio_lectivo"] == 2026
    assert body["kpis"]["solicitudes_pendientes"] == 5
    assert body["kpis"]["cuentas_sin_activar"] == 4
    assert len(body["solicitudes"]) == 5
    assert len(body["avance_secciones"]) == 4
    assert body["trimestre_actual"]["nombre"] == "III Trimestre"
    assert body["trimestre_actual"]["estado"] == "En Evaluación"
    assert body["trimestre_actual"]["version"] == 1
    assert body["resumen_cuentas"]["activas"] == 10


def test_atender_solicitud_actualiza_estado_y_reduce_pendientes() -> None:
    client, repo, _ = _preparar_cliente_sin_bd()
    sol_id = str(repo.solicitudes[0].id)

    resp = client.patch(f"/api/v1/institucion/solicitudes/{sol_id}/atender")

    assert resp.status_code == 200
    assert resp.json()["atendida"] is True
    assert resp.json()["no_leida"] is False

    tablero = client.get(TABLERO).json()
    assert tablero["kpis"]["solicitudes_pendientes"] == 4


def test_atender_solicitud_inexistente_o_invalida_responde_404() -> None:
    client, _, _ = _preparar_cliente_sin_bd()

    assert client.patch("/api/v1/institucion/solicitudes/no-existe/atender").status_code == 404
    assert client.patch(f"/api/v1/institucion/solicitudes/{uuid.uuid4()}/atender").status_code == 404


def test_transicion_trimestre_y_publicacion_libreta_registran_auditoria() -> None:
    client, _, repo_aud = _preparar_cliente_sin_bd()

    r1 = client.post(f"{TRIMESTRES}/3/transicion", json={"accion": "cierre_preliminar", "version": 1})
    assert r1.status_code == 200
    assert r1.json()["estado"] == "Cierre Preliminar"
    assert r1.json()["version"] == 2

    r2 = client.post(f"{TRIMESTRES}/3/transicion", json={"accion": "cerrar", "version": 2})
    assert r2.status_code == 200
    assert r2.json()["estado"] == "Cerrado"
    assert r2.json()["version"] == 3

    r3 = client.post(f"{TRIMESTRES}/3/publicar-libreta", json={"version": 3})
    assert r3.status_code == 200
    assert r3.json()["libreta_publicada"] is True
    assert r3.json()["version"] == 4

    assert repo_aud.eventos[0]["tipo"] == "Libreta"
    assert repo_aud.eventos[0]["valor_anterior"] == {"texto": "No publicada"}
    assert repo_aud.eventos[0]["valor_nuevo"] == {"texto": "Publicada"}
    assert repo_aud.eventos[1]["tipo"] == "Estado"
    assert repo_aud.eventos[1]["valor_nuevo"] == {"texto": "Cerrado"}
    assert repo_aud.eventos[2]["tipo"] == "Estado"
    assert repo_aud.eventos[2]["valor_nuevo"] == {"texto": "Cierre Preliminar"}


def test_reapertura_con_motivo_y_ugel_registra_auditoria_y_despublica_libreta() -> None:
    client, _, repo_aud = _preparar_cliente_sin_bd(rol="direccion")

    resp = client.post(
        f"{TRIMESTRES}/2/transicion",
        json={
            "accion": "reabrir",
            "motivo": "Corrección del nivel de 2 estudiantes de 4.° C en Matemática",
            "acta_emitida_siagie": True,
            "documento_ugel": "Oficio N.° 0345-2026-UGEL-HGA",
            "version": 1,
        },
    )

    assert resp.status_code == 200
    body = resp.json()
    assert body["estado"] == "Cierre Preliminar"
    assert body["reabierto"] is True
    assert body["libreta_publicada"] is False
    assert body["version"] == 2

    ultimo = repo_aud.eventos[0]
    assert ultimo["tipo"] == "Reapertura"
    assert ultimo["rol"] == "Dirección"
    assert "Oficio N.° 0345-2026-UGEL-HGA" in ultimo["entidad"]
    assert ultimo["valor_anterior"] == {"texto": "Cerrado"}
    assert ultimo["valor_nuevo"] == {"texto": "Cierre Preliminar"}


def test_reapertura_422_salto_invalido_409_y_conflicto_version_409() -> None:
    client, _, _ = _preparar_cliente_sin_bd()

    r_422 = client.post(f"{TRIMESTRES}/2/transicion", json={"accion": "reabrir", "motivo": "muy corto"})
    assert r_422.status_code == 422
    assert r_422.json()["status"] == 422

    r_409 = client.post(f"{TRIMESTRES}/3/transicion", json={"accion": "cerrar"})
    assert r_409.status_code == 409
    assert r_409.json()["status"] == 409

    r_ver_409 = client.post(
        f"{TRIMESTRES}/3/transicion",
        json={"accion": "cierre_preliminar", "version": 99},
    )
    assert r_ver_409.status_code == 409

    r_pub_409 = client.post(f"{TRIMESTRES}/3/publicar-libreta")
    assert r_pub_409.status_code == 409


@pytest.mark.parametrize("rol", ["docente", "secretariaAcademica", "auxiliar", "apoderado", "estudiante"])
def test_rechaza_403_para_roles_no_autorizados(rol: str) -> None:
    client, _, _ = _preparar_cliente_sin_bd(rol=rol)

    assert client.get(TABLERO).status_code == 403
    assert client.patch(f"/api/v1/institucion/solicitudes/{uuid.uuid4()}/atender").status_code == 403
    assert client.get(TRIMESTRES).status_code == 403
    assert client.post(f"{TRIMESTRES}/3/transicion", json={"accion": "cierre_preliminar"}).status_code == 403
    assert client.post(f"{TRIMESTRES}/2/publicar-libreta").status_code == 403


def test_direccion_solo_puede_reabrir_y_publicar_libreta() -> None:
    client, _, _ = _preparar_cliente_sin_bd(rol="direccion")

    assert client.get(TABLERO).status_code == 403
    assert client.get(TRIMESTRES).status_code == 403
    assert client.post(f"{TRIMESTRES}/3/transicion", json={"accion": "cierre_preliminar"}).status_code == 403
    assert client.post(f"{TRIMESTRES}/3/transicion", json={"accion": "cerrar"}).status_code == 403


def test_sin_sesion_rechaza_401() -> None:
    app = crear_app()

    def _sin_sesion():
        yield None

    app.dependency_overrides[obtener_sesion_bd] = _sin_sesion
    client = crear_cliente(app)

    assert client.get(TABLERO).status_code == 401
    assert client.post(f"{TRIMESTRES}/3/publicar-libreta").status_code == 401


@pytest.mark.integracion
def test_ciclo_trimestres_tablero_solicitudes_version_y_auditoria_en_bd(app_bd, sesion_bd) -> None:
    admin_cta = crear_cuenta(
        sesion_bd, rol="administrador", documento="10456723", nombres="Marco", apellidos="Ayala Sulca"
    )
    crear_cuenta(sesion_bd, rol="direccion", documento="09871245", nombres="Gloria", apellidos="Mendoza Yupanqui")
    docente_cta = crear_cuenta(
        sesion_bd, rol="docente", documento="41257836", nombres="Julio", apellidos="Gamboa Rojas"
    )
    crear_cuenta(
        sesion_bd,
        rol="apoderado",
        documento="45876102",
        nombres="Luis",
        apellidos="Quispe",
        estado="pendiente",
        contrasena=None,
    )

    anio = AnioLectivo(anio=2026, fechaInicio=date(2026, 3, 9), fechaFin=date(2026, 12, 18), vigente=True)
    sesion_bd.add(anio)
    sesion_bd.flush()

    t1 = Trimestre(
        anioLectivoId=anio.id,
        numero=1,
        nombre="I Trimestre",
        fechaInicio=date(2026, 3, 9),
        fechaFin=date(2026, 5, 29),
        estado="cerrado",
        libretaPublicada=True,
    )
    t2 = Trimestre(
        anioLectivoId=anio.id,
        numero=2,
        nombre="II Trimestre",
        fechaInicio=date(2026, 6, 1),
        fechaFin=date(2026, 8, 28),
        estado="cerrado",
        libretaPublicada=True,
    )
    t3 = Trimestre(
        anioLectivoId=anio.id,
        numero=3,
        nombre="III Trimestre",
        fechaInicio=date(2026, 9, 14),
        fechaFin=date(2026, 12, 18),
        estado="enEvaluacion",
        libretaPublicada=False,
    )
    sesion_bd.add_all([t1, t2, t3])
    sesion_bd.add(
        Seccion(anioLectivoId=anio.id, nivel="secundaria", grado=3, letra="B", tutorId=docente_cta.personal.id)
    )
    sol = SolicitudOperativa(
        tipo="cuenta",
        remitenteId=admin_cta.usuario.id,
        remitenteNombre="Secretaría Académica",
        asunto="Restablecer contraseña",
        detalle="Cuenta bloqueada",
        rutaDestino="/cuentas",
    )
    sesion_bd.add(sol)
    sesion_bd.flush()

    admin = crear_cliente(app_bd)
    assert iniciar_sesion(admin, "10456723", CONTRASENA_PRUEBA).status_code == 200

    tablero = admin.get(TABLERO)
    assert tablero.status_code == 200
    assert tablero.json()["kpis"]["solicitudes_pendientes"] == 1
    assert tablero.json()["trimestre_actual"]["version"] == 1

    atendida = admin.patch(f"/api/v1/institucion/solicitudes/{sol.id}/atender", headers=IP)
    assert atendida.status_code == 200
    assert atendida.json()["atendida"] is True
    assert admin.get(TABLERO).json()["kpis"]["solicitudes_pendientes"] == 0

    r_pre = admin.post(f"{TRIMESTRES}/3/transicion", json={"accion": "cierre_preliminar", "version": 1}, headers=IP)
    assert r_pre.status_code == 200
    assert r_pre.json()["version"] == 2

    # Versión obsoleta rechazada con 409
    r_conflicto = admin.post(f"{TRIMESTRES}/3/transicion", json={"accion": "cerrar", "version": 1}, headers=IP)
    assert r_conflicto.status_code == 409
    assert r_conflicto.headers["content-type"].startswith("application/problem+json")

    r_cerrar = admin.post(f"{TRIMESTRES}/3/transicion", json={"accion": "cerrar", "version": 2}, headers=IP)
    assert r_cerrar.status_code == 200
    assert r_cerrar.json()["version"] == 3

    direccion = crear_cliente(app_bd)
    assert iniciar_sesion(direccion, "09871245", CONTRASENA_PRUEBA).status_code == 200

    # Dirección no puede hacer transición regular
    assert direccion.post(f"{TRIMESTRES}/3/transicion", json={"accion": "iniciar_evaluacion"}).status_code == 403

    # Dirección publica libreta y reabre trimestre II con auditoría en PostgreSQL
    r_pub = direccion.post(f"{TRIMESTRES}/3/publicar-libreta", json={"version": 3}, headers=IP)
    assert r_pub.status_code == 200
    assert r_pub.json()["libreta_publicada"] is True
    assert r_pub.json()["version"] == 4

    r_reabrir = direccion.post(
        f"{TRIMESTRES}/2/transicion",
        json={
            "accion": "reabrir",
            "motivo": "Corrección de nivel en 4.° C autorizada por Dirección",
            "acta_emitida_siagie": True,
            "documento_ugel": "Oficio N.° 0345-2026-UGEL-HGA",
            "version": 1,
        },
        headers=IP,
    )
    assert r_reabrir.status_code == 200
    assert r_reabrir.json()["libreta_publicada"] is False
    assert r_reabrir.json()["reabierto"] is True
    assert r_reabrir.json()["version"] == 2

    eventos = list(sesion_bd.scalars(select(EventoAuditoria).order_by(EventoAuditoria.ocurridoEn.desc())))
    tipos = [e.tipo for e in eventos]
    assert "Reapertura" in tipos
    assert "Libreta" in tipos
    assert "Estado" in tipos
    ev_lib = next(e for e in eventos if e.tipo == "Libreta")
    assert ev_lib.usuarioNombre == "Gloria Mendoza Yupanqui"
    assert ev_lib.rol == "Dirección"
    assert str(ev_lib.ipOrigen) == "181.65.22.14"
