# Spec: institucion · Requirement: Tablero operativo de inicio del Administrador y ciclo de vida de trimestres (RF05, RF18, RF27, RF30, RF31)  # noqa: E501
# Spec: institucion · Requirement: Permisos de Dirección para publicación de libretas y reapertura excepcional (RF27, RF30, RF18, AC04)  # noqa: E501
# Spec: institucion · Requirement: Apertura del año lectivo con tres trimestres (RF05, RF18, HU09, AC04)
# Spec: institucion · Requirement: Corrección de fechas de un trimestre aperturado (RF05, RF18, HU09, AC04)
# Spec: institucion · Requirement: Respuesta explícita cuando no existe año lectivo vigente (RF05, AC04)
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
ANIOS = "/api/v1/institucion/anios-lectivos"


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


# --- Apertura del año lectivo (RF05, HU09) -----------------------------------------------------------


def _cuerpo_apertura(anio: int) -> dict[str, Any]:
    return {
        "anio": anio,
        "trimestres": [
            {"numero": 1, "fecha_inicio": f"{anio}-03-02", "fecha_fin": f"{anio}-05-29"},
            {"numero": 2, "fecha_inicio": f"{anio}-06-08", "fecha_fin": f"{anio}-09-11"},
            {"numero": 3, "fecha_inicio": f"{anio}-09-21", "fecha_fin": f"{anio}-12-18"},
        ],
    }


def _cliente_admin_bd(app_bd, sesion_bd):
    crear_cuenta(sesion_bd, rol="administrador", documento="10456723", nombres="Marco", apellidos="Ayala Sulca")
    cliente = crear_cliente(app_bd)
    assert iniciar_sesion(cliente, "10456723", CONTRASENA_PRUEBA).status_code == 200
    return cliente


def _anio_con_trimestres(sesion_bd, anio: int, estados: tuple[str, str, str]) -> AnioLectivo:
    registro = AnioLectivo(anio=anio, fechaInicio=date(anio, 3, 2), fechaFin=date(anio, 12, 18), vigente=True)
    sesion_bd.add(registro)
    sesion_bd.flush()
    fechas = (
        (date(anio, 3, 2), date(anio, 5, 29)),
        (date(anio, 6, 8), date(anio, 9, 11)),
        (date(anio, 9, 21), date(anio, 12, 18)),
    )
    for numero, (estado, (inicio, fin)) in enumerate(zip(estados, fechas, strict=True), start=1):
        sesion_bd.add(
            Trimestre(
                anioLectivoId=registro.id,
                numero=numero,
                nombre=("I", "II", "III")[numero - 1] + " Trimestre",
                fechaInicio=inicio,
                fechaFin=fin,
                estado=estado,
            )
        )
    sesion_bd.flush()
    return registro


def _eventos_estado(sesion_bd) -> list[EventoAuditoria]:
    return list(sesion_bd.scalars(select(EventoAuditoria).where(EventoAuditoria.tipo == "Estado")))


def test_apertura_del_primer_anio_en_base_sin_anio(app_bd, sesion_bd) -> None:
    admin = _cliente_admin_bd(app_bd, sesion_bd)
    assert admin.get(TABLERO).status_code == 404

    respuesta = admin.post(ANIOS, json=_cuerpo_apertura(2026), headers=IP)

    assert respuesta.status_code == 201, respuesta.text
    cuerpo = respuesta.json()
    assert cuerpo["anio_lectivo"] == 2026
    assert [(t["id"], t["estado"]) for t in cuerpo["trimestres"]] == [
        (1, "Aperturado"),
        (2, "Aperturado"),
        (3, "Aperturado"),
    ]
    assert admin.get(TABLERO).status_code == 200
    assert admin.get(TRIMESTRES).status_code == 200
    assert admin.get("/api/v1/institucion/secciones", params={"nivel": "Secundaria", "grado": 1}).status_code == 200


def test_auditoria_de_la_apertura(app_bd, sesion_bd) -> None:
    admin = _cliente_admin_bd(app_bd, sesion_bd)

    assert admin.post(ANIOS, json=_cuerpo_apertura(2026), headers=IP).status_code == 201

    (evento,) = _eventos_estado(sesion_bd)
    assert evento.entidad == "Año lectivo 2026"
    assert evento.valorAnterior is None
    assert evento.valorNuevo == {"texto": "Aperturado con 3 trimestres"}
    assert evento.usuarioNombre == "Marco Ayala Sulca"
    assert evento.rol == "Administrador"
    assert str(evento.ipOrigen) == "181.65.22.14"
    assert evento.ocurridoEn is not None


def test_apertura_de_un_anio_nuevo_con_el_vigente_cerrado(app_bd, sesion_bd) -> None:
    admin = _cliente_admin_bd(app_bd, sesion_bd)
    anterior = _anio_con_trimestres(sesion_bd, 2026, ("cerrado", "cerrado", "cerrado"))

    respuesta = admin.post(ANIOS, json=_cuerpo_apertura(2027), headers=IP)

    assert respuesta.status_code == 201, respuesta.text
    assert respuesta.json()["anio_lectivo"] == 2027
    sesion_bd.refresh(anterior)
    assert anterior.vigente is False
    assert len(list(sesion_bd.scalars(select(Trimestre).where(Trimestre.anioLectivoId == anterior.id)))) == 3


def test_rechazo_de_anio_nuevo_con_trimestres_sin_cerrar(app_bd, sesion_bd) -> None:
    admin = _cliente_admin_bd(app_bd, sesion_bd)
    _anio_con_trimestres(sesion_bd, 2026, ("cerrado", "cerrado", "cierrePreliminar"))

    respuesta = admin.post(ANIOS, json=_cuerpo_apertura(2027), headers=IP)

    assert respuesta.status_code == 409
    assert respuesta.headers["content-type"].startswith("application/problem+json")
    assert "cerrar" in respuesta.json()["detail"]
    assert sesion_bd.scalar(select(AnioLectivo).where(AnioLectivo.anio == 2027)) is None
    assert _eventos_estado(sesion_bd) == []


@pytest.mark.parametrize(("anio", "estado_http"), [(2026, 409), (2025, 422)])
def test_rechazo_de_anio_duplicado_o_anterior(app_bd, sesion_bd, anio: int, estado_http: int) -> None:
    admin = _cliente_admin_bd(app_bd, sesion_bd)
    _anio_con_trimestres(sesion_bd, 2026, ("cerrado", "cerrado", "cerrado"))

    respuesta = admin.post(ANIOS, json=_cuerpo_apertura(anio), headers=IP)

    assert respuesta.status_code == estado_http
    assert respuesta.headers["content-type"].startswith("application/problem+json")
    assert _eventos_estado(sesion_bd) == []


@pytest.mark.parametrize(
    "modificar",
    [
        lambda c: c["trimestres"][1].update(fecha_fin=c["trimestres"][1]["fecha_inicio"]),
        lambda c: c["trimestres"][1].update(fecha_inicio="2026-05-20"),
        lambda c: c["trimestres"][2].update(fecha_fin="2027-01-08"),
        lambda c: c["trimestres"].pop(),
    ],
    ids=["fin-igual-inicio", "solapamiento", "fuera-del-anio", "dos-trimestres"],
)
def test_rechazo_de_fechas_invalidas(app_bd, sesion_bd, modificar) -> None:
    admin = _cliente_admin_bd(app_bd, sesion_bd)
    cuerpo = _cuerpo_apertura(2026)
    modificar(cuerpo)

    respuesta = admin.post(ANIOS, json=cuerpo, headers=IP)

    assert respuesta.status_code == 422
    assert respuesta.headers["content-type"].startswith("application/problem+json")
    assert sesion_bd.scalar(select(AnioLectivo).where(AnioLectivo.anio == 2026)) is None


@pytest.mark.parametrize("rol", ["direccion", "secretariaAcademica", "docente", "auxiliar", "apoderado", "estudiante"])
def test_rechazo_de_apertura_para_otros_roles(app_bd, sesion_bd, rol: str) -> None:
    siagie = "05123487210042" if rol == "estudiante" else None
    crear_cuenta(sesion_bd, rol=rol, documento="40128833", codigo_siagie=siagie)
    cliente = crear_cliente(app_bd)
    assert iniciar_sesion(cliente, "40128833", CONTRASENA_PRUEBA).status_code == 200

    respuesta = cliente.post(ANIOS, json=_cuerpo_apertura(2026), headers=IP)

    assert respuesta.status_code == 403
    assert sesion_bd.scalar(select(AnioLectivo)) is None
    assert _eventos_estado(sesion_bd) == []


# --- Corrección de fechas de un trimestre aperturado (RF05) -----------------------------------------


def test_correccion_valida_de_fechas_con_auditoria(app_bd, sesion_bd) -> None:
    admin = _cliente_admin_bd(app_bd, sesion_bd)
    _anio_con_trimestres(sesion_bd, 2026, ("aperturado", "aperturado", "aperturado"))

    respuesta = admin.patch(
        f"{TRIMESTRES}/2/fechas",
        json={"fecha_inicio": "2026-06-08", "fecha_fin": "2026-09-18", "version": 1},
        headers=IP,
    )

    assert respuesta.status_code == 200, respuesta.text
    assert respuesta.json()["version"] == 2
    assert respuesta.json()["fecha_inicio"] == "2026-06-08"
    assert respuesta.json()["fecha_fin"] == "2026-09-18"
    (evento,) = _eventos_estado(sesion_bd)
    assert evento.entidad == "II Trimestre 2026"
    assert evento.valorAnterior == {"texto": "2026-06-08 – 2026-09-11"}
    assert evento.valorNuevo == {"texto": "2026-06-08 – 2026-09-18"}
    assert str(evento.ipOrigen) == "181.65.22.14"


@pytest.mark.parametrize("estado", ["enEvaluacion", "cierrePreliminar", "cerrado"])
def test_rechazo_de_correccion_si_no_esta_aperturado(app_bd, sesion_bd, estado: str) -> None:
    admin = _cliente_admin_bd(app_bd, sesion_bd)
    _anio_con_trimestres(sesion_bd, 2026, (estado, "aperturado", "aperturado"))

    respuesta = admin.patch(
        f"{TRIMESTRES}/1/fechas",
        json={"fecha_inicio": "2026-03-02", "fecha_fin": "2026-05-30", "version": 1},
        headers=IP,
    )

    assert respuesta.status_code == 409
    assert respuesta.headers["content-type"].startswith("application/problem+json")
    assert _eventos_estado(sesion_bd) == []


@pytest.mark.parametrize(
    ("cuerpo", "estado_http"),
    [
        ({"fecha_inicio": "2026-05-20", "fecha_fin": "2026-09-11", "version": 1}, 422),
        ({"fecha_inicio": "2026-06-08", "fecha_fin": "2026-09-25", "version": 1}, 422),
        ({"fecha_inicio": "2026-06-08", "fecha_fin": "2026-09-18", "version": 7}, 409),
    ],
    ids=["solapa-i", "solapa-iii", "version"],
)
def test_rechazo_por_solapamiento_o_version(app_bd, sesion_bd, cuerpo: dict, estado_http: int) -> None:
    admin = _cliente_admin_bd(app_bd, sesion_bd)
    _anio_con_trimestres(sesion_bd, 2026, ("aperturado", "aperturado", "aperturado"))

    respuesta = admin.patch(f"{TRIMESTRES}/2/fechas", json=cuerpo, headers=IP)

    assert respuesta.status_code == estado_http
    assert respuesta.headers["content-type"].startswith("application/problem+json")
    assert _eventos_estado(sesion_bd) == []
    t2 = sesion_bd.scalar(select(Trimestre).where(Trimestre.numero == 2))
    assert t2.version == 1 and t2.fechaFin == date(2026, 9, 11)


@pytest.mark.parametrize("rol", ["direccion", "secretariaAcademica", "docente"])
def test_rechazo_de_correccion_para_otros_roles(app_bd, sesion_bd, rol: str) -> None:
    crear_cuenta(sesion_bd, rol=rol, documento="40128833")
    _anio_con_trimestres(sesion_bd, 2026, ("aperturado", "aperturado", "aperturado"))
    cliente = crear_cliente(app_bd)
    assert iniciar_sesion(cliente, "40128833", CONTRASENA_PRUEBA).status_code == 200

    respuesta = cliente.patch(
        f"{TRIMESTRES}/2/fechas",
        json={"fecha_inicio": "2026-06-08", "fecha_fin": "2026-09-18", "version": 1},
        headers=IP,
    )

    assert respuesta.status_code == 403
    assert _eventos_estado(sesion_bd) == []


# --- Respuesta explícita sin año lectivo vigente (RF05) ---------------------------------------------

TIPO_SIN_ANIO = "https://portal.mariscal.edu.pe/problemas/sin-anio-lectivo"


@pytest.mark.parametrize(
    ("ruta", "parametros"),
    [
        (TABLERO, None),
        (TRIMESTRES, None),
        ("/api/v1/institucion/secciones", {"nivel": "Secundaria", "grado": 1}),
        ("/api/v1/matriculas/sin-seccion", None),
    ],
    ids=["tablero", "trimestres", "secciones", "sin-seccion"],
)
def test_sin_anio_vigente_responde_tipo_sin_anio_lectivo(app_bd, sesion_bd, ruta: str, parametros) -> None:
    admin = _cliente_admin_bd(app_bd, sesion_bd)

    respuesta = admin.get(ruta, params=parametros)

    assert respuesta.status_code == 404
    assert respuesta.headers["content-type"].startswith("application/problem+json")
    assert respuesta.json()["type"] == TIPO_SIN_ANIO
    assert "abrir" in respuesta.json()["detail"]


def test_seccion_inexistente_con_anio_vigente_responde_no_encontrado(app_bd, sesion_bd) -> None:
    admin = _cliente_admin_bd(app_bd, sesion_bd)
    _anio_con_trimestres(sesion_bd, 2026, ("aperturado", "aperturado", "aperturado"))

    respuesta = admin.get("/api/v1/institucion/asignaciones", params={"seccion_id": str(uuid.uuid4())})

    assert respuesta.status_code == 404
    assert respuesta.json()["type"].endswith("/no-encontrado")
