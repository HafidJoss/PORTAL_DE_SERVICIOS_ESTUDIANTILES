# Spec: institucion · Requirement: Activación y desactivación de áreas curriculares del catálogo (RF03, RF18, HU08, AC04)  # noqa: E501
# Spec: institucion · Requirement: Catálogo oficial de asignaturas y competencias CNEB (RF03, HU08, AC04)
# Spec: institucion · Requirement: Gestión de secciones, catálogo CNEB y asignaciones docentes (RF03, RF04, RF18, HU08, AC04)  # noqa: E501
"""Pruebas de contrato e integración del catálogo escolar y asignaciones sobre PostgreSQL."""

import uuid
from dataclasses import dataclass
from datetime import date
from typing import Any

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import obtener_sesion_bd
from app.core.directorio import PerfilPersona, PersonalActivo, ResumenCuentasDirectorio
from app.core.ocupacion import obtener_ocupacion, registrar_ocupacion
from app.main import crear_app
from app.modules.auditoria.models import EventoAuditoria
from app.modules.auditoria.service import ServicioAuditoria
from app.modules.institucion.dependencies import obtener_servicio_institucion
from app.modules.institucion.models import AnioLectivo, AsignacionDocente, Asignatura, Competencia, Seccion
from app.modules.institucion.service import ServicioInstitucion
from app.modules.matriculas.models import Matricula
from tests.conftest import crear_app_prueba, crear_cliente, iniciar_sesion
from tests.fabricas import CONTRASENA_PRUEBA, crear_cuenta

SECCIONES = "/api/v1/institucion/secciones"
ASIGNATURAS = "/api/v1/institucion/asignaturas"
ASIGNACIONES = "/api/v1/institucion/asignaciones"
IP = {"X-Forwarded-For": "181.65.22.14"}


@dataclass
class _AnioMem:
    id: uuid.UUID
    anio: int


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
class _AsignaturaMem:
    id: uuid.UUID
    nombre: str
    nivel: str
    activa: bool = True


@dataclass
class _CompetenciaMem:
    id: uuid.UUID
    asignaturaId: uuid.UUID | None
    codigo: str
    nombre: str
    esTransversal: bool
    orden: int


@dataclass
class _AsignacionMem:
    id: uuid.UUID
    seccionId: uuid.UUID
    asignaturaId: uuid.UUID
    titularId: uuid.UUID | None = None
    suplenteId: uuid.UUID | None = None


class _RepoAuditoriaMem:
    def __init__(self) -> None:
        self.eventos: list[dict[str, Any]] = []

    def insertar(self, **kwargs: Any) -> dict[str, Any]:
        self.eventos.insert(0, kwargs)
        return kwargs

    def listar(self, *, tipo: str | None = None) -> list[Any]:
        return [e for e in self.eventos if tipo in (None, "Todos") or e["tipo"] == tipo]


class _DirectorioMem:
    def __init__(self, personal: list[PersonalActivo]) -> None:
        self._personal = personal

    def perfil_de_usuario(self, sesion: Any, usuario_id: uuid.UUID) -> PerfilPersona | None:
        return PerfilPersona(persona_id=uuid.uuid4(), nombres="Marco", apellidos="Ayala Sulca")

    def estudiantes_de_apoderado(self, sesion: Any, apoderado_id: uuid.UUID) -> set[uuid.UUID]:
        return set()

    def listar_personal_activo(self, sesion: Any, cargos: tuple[str, ...] | None = None) -> list[PersonalActivo]:
        if cargos is None:
            return list(self._personal)
        return [p for p in self._personal if p.cargo in cargos]

    def resumen_estados_cuentas(self, sesion: Any) -> ResumenCuentasDirectorio:
        return ResumenCuentasDirectorio(activas=5, pendientes=1, bloqueadas=0)


class _OcupacionMem:
    def __init__(self, seccion_ocupada_id: uuid.UUID) -> None:
        self._ocupada = seccion_ocupada_id

    def contar_en_seccion(self, sesion: Any, seccion_id: uuid.UUID) -> int:
        return 25 if seccion_id == self._ocupada else 0

    def contar_por_secciones(self, sesion: Any, seccion_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
        return {sid: (25 if sid == self._ocupada else 0) for sid in seccion_ids}


class _RepoCatalogoMem:
    def __init__(
        self,
        anio_id: uuid.UUID,
        secciones: list[_SeccionMem],
        asignaturas: list[_AsignaturaMem],
        competencias: list[_CompetenciaMem],
        asignaciones: list[_AsignacionMem],
    ) -> None:
        self.anio = _AnioMem(id=anio_id, anio=2026)
        self.secciones = secciones
        self.asignaturas = asignaturas
        self.competencias = competencias
        self.asignaciones = asignaciones

    def obtener_anio_vigente(self):
        return self.anio

    def listar_secciones(self, anio_lectivo_id: uuid.UUID, *, nivel=None, grado=None):
        res = [
            s
            for s in self.secciones
            if s.anioLectivoId == anio_lectivo_id
            and (nivel is None or s.nivel == nivel)
            and (grado is None or s.grado == grado)
        ]
        return sorted(res, key=lambda s: (s.nivel, s.grado, s.letra))

    def obtener_seccion(self, seccion_id: uuid.UUID):
        return next((s for s in self.secciones if s.id == seccion_id), None)

    def crear_seccion(self, *, anio_lectivo_id, nivel, grado, letra, tutor_id, auxiliar_id):
        nueva = _SeccionMem(uuid.uuid4(), anio_lectivo_id, nivel, grado, letra, tutor_id, auxiliar_id)
        self.secciones.append(nueva)
        return nueva

    def actualizar_seccion(self, seccion_id: uuid.UUID, **campos: Any):
        sec = self.obtener_seccion(seccion_id)
        if sec is None:
            return None
        for k, v in campos.items():
            setattr(sec, k, v)
        return sec

    def eliminar_asignaciones_de_seccion(self, seccion_id: uuid.UUID) -> int:
        antes = len(self.asignaciones)
        self.asignaciones = [a for a in self.asignaciones if a.seccionId != seccion_id]
        return antes - len(self.asignaciones)

    def eliminar_seccion(self, seccion_id: uuid.UUID) -> bool:
        sec = self.obtener_seccion(seccion_id)
        if sec is None:
            return False
        self.secciones.remove(sec)
        return True

    def listar_asignaturas(self, *, nivel=None, solo_activas=False):
        return [
            a for a in self.asignaturas if (nivel is None or a.nivel == nivel) and (a.activa or not solo_activas)
        ]

    def obtener_asignatura_por_id(self, asignatura_id: uuid.UUID):
        return next((a for a in self.asignaturas if a.id == asignatura_id), None)

    def obtener_asignatura_por_nombre_y_nivel(self, nombre: str, nivel: str):
        return next((a for a in self.asignaturas if a.nombre == nombre and a.nivel == nivel), None)

    def listar_competencias(self, *, asignatura_ids=None, solo_transversales=False):
        if solo_transversales:
            return [c for c in self.competencias if c.esTransversal]
        ids = set(asignatura_ids or [])
        return [c for c in self.competencias if c.asignaturaId in ids]

    def listar_asignaciones_seccion(self, seccion_id: uuid.UUID):
        return [a for a in self.asignaciones if a.seccionId == seccion_id]

    def obtener_asignacion(self, seccion_id: uuid.UUID, asignatura_id: uuid.UUID):
        return next(
            (a for a in self.asignaciones if a.seccionId == seccion_id and a.asignaturaId == asignatura_id),
            None,
        )

    def guardar_asignacion(self, *, seccion_id, asignatura_id, titular_id, suplente_id):
        asg = self.obtener_asignacion(seccion_id, asignatura_id)
        if asg is None:
            asg = _AsignacionMem(uuid.uuid4(), seccion_id, asignatura_id, titular_id, suplente_id)
            self.asignaciones.append(asg)
        else:
            asg.titularId = titular_id
            asg.suplenteId = suplente_id
        return asg


def _preparar_cliente_sin_bd(rol: str = "administrador"):
    anio_id = uuid.uuid4()
    doc1 = PersonalActivo(uuid.uuid4(), uuid.uuid4(), "Prof. Julio Gamboa Rojas", "docente", "41257836", "activa")
    doc2 = PersonalActivo(uuid.uuid4(), uuid.uuid4(), "Prof. Rosa Cárdenas Palomino", "docente", "42257837", "activa")
    doc3 = PersonalActivo(uuid.uuid4(), uuid.uuid4(), "Prof. Miriam Huamaní Torres", "docente", "43257838", "activa")
    doc4 = PersonalActivo(uuid.uuid4(), uuid.uuid4(), "Prof. Lucía Tineo Prado", "docente", "44257839", "activa")
    aux1 = PersonalActivo(uuid.uuid4(), uuid.uuid4(), "Sr. Héctor Palomino Ayala", "auxiliar", "45257840", "activa")
    aux2 = PersonalActivo(uuid.uuid4(), uuid.uuid4(), "Sra. Elena Rojas Najarro", "auxiliar", "46257841", "activa")

    s1p = _SeccionMem(uuid.uuid4(), anio_id, "secundaria", 1, "P")
    s2a = _SeccionMem(uuid.uuid4(), anio_id, "secundaria", 2, "A", doc3.personal_id, aux1.personal_id)
    s3b = _SeccionMem(uuid.uuid4(), anio_id, "secundaria", 3, "B", doc2.personal_id, aux1.personal_id)

    asig_ccss = _AsignaturaMem(uuid.uuid4(), "Ciencias Sociales", "secundaria")
    competencias = [
        _CompetenciaMem(uuid.uuid4(), asig_ccss.id, "C1", "Construye interpretaciones históricas", False, 1),
        _CompetenciaMem(uuid.uuid4(), None, "C1", "Se desenvuelve en entornos virtuales", True, 1),
        _CompetenciaMem(uuid.uuid4(), None, "C2", "Gestiona su aprendizaje de manera autónoma", True, 2),
    ]
    asignaciones = [_AsignacionMem(uuid.uuid4(), s2a.id, asig_ccss.id, doc3.personal_id, None)]

    repo = _RepoCatalogoMem(anio_id, [s1p, s2a, s3b], [asig_ccss], competencias, asignaciones)
    repo_aud = _RepoAuditoriaMem()
    personal = [doc1, doc2, doc3, doc4, aux1, aux2]
    servicio = ServicioInstitucion(
        repo,
        auditoria=ServicioAuditoria(repo_aud),
        directorio=_DirectorioMem(personal),
        ocupacion=_OcupacionMem(s3b.id),
    )
    app = crear_app_prueba(rol=rol)
    app.dependency_overrides[obtener_servicio_institucion] = lambda: servicio
    return crear_cliente(app), repo_aud, s1p, s2a, s3b, {
        "doc1": doc1,
        "doc2": doc2,
        "doc3": doc3,
        "doc4": doc4,
        "aux1": aux1,
        "aux2": aux2,
    }


def test_secciones_listar_crear_editar_y_eliminar_vacia_con_auditoria() -> None:
    client, repo_aud, s1p, _, s3b, per = _preparar_cliente_sin_bd()

    r_list = client.get(SECCIONES, params={"nivel": "Secundaria", "grado": 1})
    assert r_list.status_code == 200
    body = r_list.json()
    assert body["nivel"] == "Secundaria"
    assert body["grado"] == 1
    assert any(s["id"] == str(s1p.id) and s["cantidad_estudiantes"] == 0 for s in body["secciones"])
    assert len(body["letras_disponibles"]) >= 1
    assert any(
        d["id"] == str(per["doc1"].personal_id) and d["estado"] == "activa"
        for d in body["docentes_disponibles"]
    )

    letra_libre = body["letras_disponibles"][0]
    r_create = client.post(
        SECCIONES,
        json={
            "nivel": "Secundaria",
            "grado": 1,
            "letra": letra_libre,
            "tutor_id": str(per["doc1"].personal_id),
            "auxiliar_id": str(per["aux1"].personal_id),
        },
    )
    assert r_create.status_code == 201
    creada = r_create.json()
    assert creada["letra"] == letra_libre
    assert creada["cantidad_estudiantes"] == 0
    assert creada["tutor_id"] == str(per["doc1"].personal_id)

    r_dup = client.post(
        SECCIONES,
        json={
            "nivel": "Secundaria",
            "grado": 1,
            "letra": letra_libre,
            "tutor_id": str(per["doc1"].personal_id),
            "auxiliar_id": str(per["aux1"].personal_id),
        },
    )
    assert r_dup.status_code == 409

    r_patch = client.patch(
        f"{SECCIONES}/{creada['id']}",
        json={
            "tutor_id": str(per["doc2"].personal_id),
            "auxiliar_id": str(per["aux2"].personal_id),
        },
    )
    assert r_patch.status_code == 200
    assert r_patch.json()["tutor"] == "Prof. Rosa Cárdenas Palomino"
    assert r_patch.json()["tutor_id"] == str(per["doc2"].personal_id)

    assert client.delete(f"{SECCIONES}/{s3b.id}").status_code == 409

    r_del_ok = client.delete(f"{SECCIONES}/{creada['id']}")
    assert r_del_ok.status_code == 200
    assert r_del_ok.json()["eliminada"] is True

    assert any(e["valor_nuevo"] == {"texto": "Eliminada"} for e in repo_aud.eventos)
    assert any("Creada" in e["valor_nuevo"]["texto"] for e in repo_aud.eventos)


def test_asignaturas_cneb_y_asignaciones_docentes_con_alerta_licencia() -> None:
    client, repo_aud, _, s2a, _, per = _preparar_cliente_sin_bd()

    r_asig = client.get(ASIGNATURAS, params={"nivel": "Transversales"})
    assert r_asig.status_code == 200
    asig_body = r_asig.json()
    assert len(asig_body["asignaturas"]) == 1
    assert len(asig_body["asignaturas"][0]["competencias"]) == 2

    r_asg = client.get(ASIGNACIONES, params={"seccion_id": str(s2a.id)})
    assert r_asg.status_code == 200
    ccss = next(f for f in r_asg.json()["asignaciones"] if f["asignatura"] == "Ciencias Sociales")
    assert "licencia" in (ccss["alerta"] or "").lower()

    r_upd = client.patch(
        ASIGNACIONES,
        json={
            "seccion_id": str(s2a.id),
            "asignatura": "Ciencias Sociales",
            "suplente_id": str(per["doc4"].personal_id),
        },
    )
    assert r_upd.status_code == 200
    assert r_upd.json()["suplente"] == "Prof. Lucía Tineo Prado"
    assert r_upd.json()["suplente_id"] == str(per["doc4"].personal_id)
    assert not r_upd.json()["alerta"]
    assert repo_aud.eventos[0]["valor_nuevo"] == {"texto": "Prof. Lucía Tineo Prado"}


def test_uuid_invalido_en_secciones_o_asignaciones_responde_404() -> None:
    client, _, _, _, _, per = _preparar_cliente_sin_bd()

    assert client.patch(f"{SECCIONES}/S3B", json={"tutor_id": str(per["doc1"].personal_id)}).status_code == 404
    assert client.delete(f"{SECCIONES}/S3B").status_code == 404
    assert client.get(ASIGNACIONES, params={"seccion_id": "no-uuid"}).status_code == 404


@pytest.mark.parametrize("rol", ["direccion", "secretariaAcademica", "docente", "auxiliar", "apoderado", "estudiante"])
def test_catalogo_rechaza_403_a_roles_no_administradores(rol: str) -> None:
    client, _, s1p, _, _, _ = _preparar_cliente_sin_bd(rol=rol)

    assert client.get(SECCIONES).status_code == 403
    assert client.get(ASIGNATURAS).status_code == 403
    assert client.get(ASIGNACIONES).status_code == 403
    assert client.delete(f"{SECCIONES}/{s1p.id}").status_code == 403


def test_catalogo_rechaza_401_sin_sesion() -> None:
    app = crear_app()

    def _sin_sesion():
        yield None

    app.dependency_overrides[obtener_sesion_bd] = _sin_sesion
    client = crear_cliente(app)

    assert client.get(SECCIONES).status_code == 401
    assert client.get(ASIGNATURAS).status_code == 401


@pytest.mark.integracion
def test_catalogo_secciones_ocupacion_asignaciones_y_auditoria_en_bd(app_bd, sesion_bd: Session) -> None:
    crear_cuenta(sesion_bd, rol="administrador", documento="10456723", nombres="Marco", apellidos="Ayala Sulca")
    doc1 = crear_cuenta(sesion_bd, rol="docente", documento="41257836", nombres="Julio", apellidos="Gamboa Rojas")
    doc2 = crear_cuenta(sesion_bd, rol="docente", documento="42257837", nombres="Miriam", apellidos="Huamaní Torres")
    doc3 = crear_cuenta(sesion_bd, rol="docente", documento="43257838", nombres="Lucía", apellidos="Tineo Prado")
    aux1 = crear_cuenta(sesion_bd, rol="auxiliar", documento="44257839", nombres="Héctor", apellidos="Palomino Ayala")
    est = crear_cuenta(sesion_bd, rol="estudiante", documento="72458193", nombres="Camila", apellidos="Soto Ramos")
    assert doc1.personal is not None and doc2.personal is not None and doc3.personal is not None
    assert aux1.personal is not None and est.estudiante is not None

    anio = AnioLectivo(anio=2026, fechaInicio=date(2026, 3, 9), fechaFin=date(2026, 12, 18), vigente=True)
    sesion_bd.add(anio)
    sesion_bd.flush()

    sec_ocupada = Seccion(
        anioLectivoId=anio.id,
        nivel="secundaria",
        grado=3,
        letra="B",
        tutorId=doc1.personal.id,
        auxiliarId=aux1.personal.id,
    )
    asig_ccss = Asignatura(nombre="Ciencias Sociales", nivel="secundaria")
    sesion_bd.add_all([sec_ocupada, asig_ccss])
    sesion_bd.flush()

    sesion_bd.add_all(
        [
            Competencia(
                asignaturaId=asig_ccss.id,
                codigo="C1",
                nombre="Construye interpretaciones",
                esTransversal=False,
                orden=1,
            ),
            Competencia(asignaturaId=None, codigo="CT1", nombre="Entornos virtuales TIC", esTransversal=True, orden=1),
            Matricula(
                estudianteId=est.estudiante.id,
                anioLectivoId=anio.id,
                seccionId=sec_ocupada.id,
                nivel="secundaria",
                grado=3,
                estado="activo",
            ),
        ]
    )
    sesion_bd.flush()

    class _OcupacionMatriculaBD:
        def contar_en_seccion(self, sesion: Session, seccion_id: uuid.UUID) -> int:
            return int(
                sesion.scalar(select(func.count()).select_from(Matricula).where(Matricula.seccionId == seccion_id)) or 0
            )

        def contar_por_secciones(self, sesion: Session, seccion_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
            if not seccion_ids:
                return {}
            filas = sesion.execute(
                select(Matricula.seccionId, func.count())
                .where(Matricula.seccionId.in_(seccion_ids))
                .group_by(Matricula.seccionId)
            )
            return {sid: int(total) for sid, total in filas if sid is not None}

    ocupacion_previa = obtener_ocupacion()
    reemplazo_ocupacion = ocupacion_previa.contar_en_seccion(sesion_bd, sec_ocupada.id) == 0
    if reemplazo_ocupacion:
        registrar_ocupacion(_OcupacionMatriculaBD())

    try:
        admin = crear_cliente(app_bd)
        assert iniciar_sesion(admin, "10456723", CONTRASENA_PRUEBA).status_code == 200

        r_lista = admin.get(SECCIONES, params={"nivel": "Secundaria", "grado": 3})
        assert r_lista.status_code == 200
        assert r_lista.json()["secciones"][0]["cantidad_estudiantes"] == 1

        r_crea = admin.post(
            SECCIONES,
            json={
                "nivel": "Secundaria",
                "grado": 2,
                "letra": "A",
                "tutor_id": str(doc2.personal.id),
                "auxiliar_id": str(aux1.personal.id),
            },
            headers=IP,
        )
        assert r_crea.status_code == 201
        sec_nueva_id = r_crea.json()["id"]

        r_tit = admin.patch(
            ASIGNACIONES,
            json={
                "seccion_id": sec_nueva_id,
                "asignatura": "Ciencias Sociales",
                "titular_id": str(doc2.personal.id),
            },
            headers=IP,
        )
        assert r_tit.status_code == 200
        assert "licencia" in (r_tit.json()["alerta"] or "").lower()

        r_sup = admin.patch(
            ASIGNACIONES,
            json={
                "seccion_id": sec_nueva_id,
                "asignatura": "Ciencias Sociales",
                "suplente_id": str(doc3.personal.id),
            },
            headers=IP,
        )
        assert r_sup.status_code == 200
        assert r_sup.json()["alerta"] is None

        # Sección con matrícula rechaza eliminación con 409
        assert admin.delete(f"{SECCIONES}/{sec_ocupada.id}", headers=IP).status_code == 409

        # Sección vacía con asignación previa se elimina limpiando asignaciones
        r_del = admin.delete(f"{SECCIONES}/{sec_nueva_id}", headers=IP)
        assert r_del.status_code == 200
        assert r_del.json()["eliminada"] is True

        eventos = list(sesion_bd.scalars(select(EventoAuditoria).where(EventoAuditoria.tipo == "Asignación")))
        assert len(eventos) >= 4
        assert any(e.valorNuevo == {"texto": "Eliminada"} for e in eventos)
        assert all(e.usuarioNombre == "Marco Ayala Sulca" for e in eventos)
    finally:
        if reemplazo_ocupacion:
            registrar_ocupacion(None)


# --- Catálogo oficial y estado activo de las áreas (RF03) -------------------------------------------


def _preparar_catalogo_bd(sesion_bd: Session) -> dict[str, Any]:
    crear_cuenta(sesion_bd, rol="administrador", documento="10456723", nombres="Marco", apellidos="Ayala Sulca")
    docente = crear_cuenta(sesion_bd, rol="docente", documento="41257836", nombres="Julio", apellidos="Gamboa Rojas")
    anio = AnioLectivo(anio=2026, fechaInicio=date(2026, 3, 2), fechaFin=date(2026, 12, 18), vigente=True)
    sesion_bd.add(anio)
    sesion_bd.flush()
    seccion = Seccion(anioLectivoId=anio.id, nivel="secundaria", grado=1, letra="A")
    matematica = Asignatura(nombre="Matemática", nivel="secundaria")
    ingles = Asignatura(nombre="Inglés como lengua extranjera", nivel="secundaria")
    sesion_bd.add_all([seccion, matematica, ingles])
    sesion_bd.flush()
    sesion_bd.add(Competencia(asignaturaId=ingles.id, codigo="C13", nombre="Se comunica oralmente en inglés"))
    sesion_bd.flush()
    return {"docente": docente, "seccion": seccion, "matematica": matematica, "ingles": ingles}


def _admin(app_bd) -> Any:
    cliente = crear_cliente(app_bd)
    assert iniciar_sesion(cliente, "10456723", CONTRASENA_PRUEBA).status_code == 200
    return cliente


def _eventos_estado(sesion_bd: Session) -> list[EventoAuditoria]:
    return list(sesion_bd.scalars(select(EventoAuditoria).where(EventoAuditoria.tipo == "Estado")))


def test_desactivar_area_sin_asignaciones_con_auditoria(app_bd, sesion_bd: Session) -> None:
    datos = _preparar_catalogo_bd(sesion_bd)
    admin = _admin(app_bd)

    respuesta = admin.patch(f"{ASIGNATURAS}/{datos['ingles'].id}/activa", json={"activa": False}, headers=IP)

    assert respuesta.status_code == 200, respuesta.text
    assert respuesta.json()["activa"] is False
    assert respuesta.json()["id"] == str(datos["ingles"].id)
    catalogo = admin.get(ASIGNATURAS, params={"nivel": "Secundaria"}).json()
    estados = {a["nombre"]: (a["id"], a["activa"]) for a in catalogo["asignaturas"]}
    assert estados["Inglés como lengua extranjera"] == (str(datos["ingles"].id), False)
    assert estados["Matemática"] == (str(datos["matematica"].id), True)
    plana = admin.get(ASIGNACIONES, params={"seccion_id": str(datos["seccion"].id)}).json()
    assert [fila["asignatura"] for fila in plana["asignaciones"]] == ["Matemática"]
    (evento,) = _eventos_estado(sesion_bd)
    assert evento.entidad == "Inglés como lengua extranjera (Secundaria)"
    assert evento.valorAnterior == {"texto": "Activa"}
    assert evento.valorNuevo == {"texto": "Inactiva"}
    assert evento.usuarioNombre == "Marco Ayala Sulca"
    assert evento.rol == "Administrador"
    assert str(evento.ipOrigen) == "181.65.22.14"


def test_rechazo_de_desactivar_area_con_docentes_asignados(app_bd, sesion_bd: Session) -> None:
    datos = _preparar_catalogo_bd(sesion_bd)
    sesion_bd.add(
        AsignacionDocente(
            seccionId=datos["seccion"].id,
            asignaturaId=datos["matematica"].id,
            titularId=datos["docente"].personal.id,
        )
    )
    sesion_bd.flush()
    admin = _admin(app_bd)

    respuesta = admin.patch(f"{ASIGNATURAS}/{datos['matematica'].id}/activa", json={"activa": False}, headers=IP)

    assert respuesta.status_code == 409
    assert respuesta.headers["content-type"].startswith("application/problem+json")
    assert "1.° A" in respuesta.json()["detail"]
    sesion_bd.refresh(datos["matematica"])
    assert datos["matematica"].activa is True
    assert _eventos_estado(sesion_bd) == []


def test_reactivar_area_inactiva_vuelve_a_la_plana(app_bd, sesion_bd: Session) -> None:
    datos = _preparar_catalogo_bd(sesion_bd)
    datos["ingles"].activa = False
    sesion_bd.flush()
    admin = _admin(app_bd)

    respuesta = admin.patch(f"{ASIGNATURAS}/{datos['ingles'].id}/activa", json={"activa": True}, headers=IP)

    assert respuesta.status_code == 200
    plana = admin.get(ASIGNACIONES, params={"seccion_id": str(datos["seccion"].id)}).json()
    assert "Inglés como lengua extranjera" in [fila["asignatura"] for fila in plana["asignaciones"]]
    (evento,) = _eventos_estado(sesion_bd)
    assert evento.valorAnterior == {"texto": "Inactiva"}
    assert evento.valorNuevo == {"texto": "Activa"}


def test_asignar_titular_en_area_inactiva_responde_422(app_bd, sesion_bd: Session) -> None:
    datos = _preparar_catalogo_bd(sesion_bd)
    datos["ingles"].activa = False
    sesion_bd.flush()
    admin = _admin(app_bd)

    respuesta = admin.patch(
        ASIGNACIONES,
        json={
            "seccion_id": str(datos["seccion"].id),
            "asignatura": "Inglés como lengua extranjera",
            "titular_id": str(datos["docente"].personal.id),
        },
        headers=IP,
    )

    assert respuesta.status_code == 422
    assert "inactiva" in respuesta.json()["detail"]
    assert sesion_bd.scalar(select(func.count()).select_from(AsignacionDocente)) == 0


@pytest.mark.parametrize("rol", ["direccion", "secretariaAcademica", "docente"])
def test_rechazo_de_cambio_de_estado_para_otros_roles(app_bd, sesion_bd: Session, rol: str) -> None:
    datos = _preparar_catalogo_bd(sesion_bd)
    crear_cuenta(sesion_bd, rol=rol, documento="40128833")
    cliente = crear_cliente(app_bd)
    assert iniciar_sesion(cliente, "40128833", CONTRASENA_PRUEBA).status_code == 200

    respuesta = cliente.patch(f"{ASIGNATURAS}/{datos['ingles'].id}/activa", json={"activa": False}, headers=IP)

    assert respuesta.status_code == 403
    sesion_bd.refresh(datos["ingles"])
    assert datos["ingles"].activa is True


def test_base_solo_migrada_devuelve_el_catalogo_oficial(app_bd_con_catalogo, sesion_bd_con_catalogo: Session) -> None:
    from migrations.datos.cneb_2016 import AREAS_CNEB

    crear_cuenta(sesion_bd_con_catalogo, rol="administrador", documento="10456723")
    admin = _admin(app_bd_con_catalogo)

    for nivel, nivel_bd in (("Primaria", "primaria"), ("Secundaria", "secundaria")):
        cuerpo = admin.get(ASIGNATURAS, params={"nivel": nivel}).json()
        esperadas = sorted(a.nombre for a in AREAS_CNEB if a.nivel == nivel_bd)
        assert sorted(a["nombre"] for a in cuerpo["asignaturas"]) == esperadas
        assert all(a["activa"] for a in cuerpo["asignaturas"])
        assert all(a["competencias"] for a in cuerpo["asignaturas"])

    transversales = admin.get(ASIGNATURAS, params={"nivel": "Transversales"}).json()
    codigos = [c["codigo"] for a in transversales["asignaturas"] for c in a["competencias"]]
    assert codigos == ["C28", "C29"]


@pytest.mark.integracion
def test_integridad_secciones_plana_auditoria_homonimos_bloqueados_y_historial_en_bd(
    app_bd, sesion_bd: Session
) -> None:
    from app.modules.asistencia.models import RegistroAsistencia

    admin_cta = crear_cuenta(
        sesion_bd, rol="administrador", documento="10456723", nombres="Marco", apellidos="Ayala Sulca"
    )
    doc_julio = crear_cuenta(
        sesion_bd, rol="docente", documento="41257836", nombres="Julio", apellidos="Gamboa Rojas"
    )
    doc_pend = crear_cuenta(
        sesion_bd,
        rol="docente",
        documento="43257838",
        nombres="Lucía",
        apellidos="Tineo Prado",
        estado="pendiente",
    )
    doc_hom1 = crear_cuenta(
        sesion_bd, rol="docente", documento="41112222", nombres="Carlos", apellidos="Quispe Ramos"
    )
    doc_hom2 = crear_cuenta(
        sesion_bd, rol="docente", documento="48889999", nombres="Carlos", apellidos="Quispe Ramos"
    )
    aux_hector = crear_cuenta(
        sesion_bd, rol="auxiliar", documento="44257839", nombres="Héctor", apellidos="Palomino Ayala"
    )
    est = crear_cuenta(
        sesion_bd,
        rol="estudiante",
        documento="72458193",
        nombres="Camila",
        apellidos="Soto Ramos",
        codigo_siagie="05123487210999",
    )
    assert admin_cta.personal and doc_julio.personal and doc_pend.personal
    assert doc_hom1.personal and doc_hom2.personal and aux_hector.personal and est.estudiante

    anio = AnioLectivo(anio=2026, fechaInicio=date(2026, 3, 2), fechaFin=date(2026, 12, 18), vigente=True)
    sesion_bd.add(anio)
    sesion_bd.flush()
    asig_mat = Asignatura(nombre="Matemática", nivel="secundaria", activa=True)
    asig_com = Asignatura(nombre="Comunicación", nivel="secundaria", activa=True)
    sesion_bd.add_all([asig_mat, asig_com])
    sesion_bd.flush()

    admin = _admin(app_bd)

    # Casos A6 y A7: auxiliar o administrador como tutor -> 422 sin auditar
    for tutor_invalido in (str(aux_hector.personal.id), str(admin_cta.personal.id)):
        r_inv = admin.post(
            SECCIONES,
            json={
                "nivel": "Secundaria",
                "grado": 3,
                "letra": "C",
                "tutor_id": tutor_invalido,
                "auxiliar_id": str(aux_hector.personal.id),
            },
            headers=IP,
        )
        assert r_inv.status_code == 422
        assert "Docente" in r_inv.json()["detail"]

    # Crear sección 3.° C con homónimo #2 y comprobar auditoría con nombre resuelto
    r_sec_c = admin.post(
        SECCIONES,
        json={
            "nivel": "Secundaria",
            "grado": 3,
            "letra": "C",
            "tutor_id": str(doc_hom2.personal.id),
            "auxiliar_id": str(aux_hector.personal.id),
        },
        headers=IP,
    )
    assert r_sec_c.status_code == 201
    sec_c_id = r_sec_c.json()["id"]
    assert r_sec_c.json()["tutor_id"] == str(doc_hom2.personal.id)
    assert r_sec_c.json()["tutor"] == "Carlos Quispe Ramos"

    # Crear sección 3.° B con Julio como tutor y titular de Matemática
    r_sec_b = admin.post(
        SECCIONES,
        json={
            "nivel": "Secundaria",
            "grado": 3,
            "letra": "B",
            "tutor_id": str(doc_julio.personal.id),
            "auxiliar_id": str(aux_hector.personal.id),
        },
        headers=IP,
    )
    assert r_sec_b.status_code == 201
    sec_b_id = r_sec_b.json()["id"]

    # Verificar que los homónimos se distinguen por documento_enmascarado y que Lucía pendiente figura disponible
    r_list = admin.get(SECCIONES, params={"nivel": "Secundaria", "grado": 3})
    assert r_list.status_code == 200
    disponibles = r_list.json()["docentes_disponibles"]
    homonimos = [d for d in disponibles if d["nombre"] == "Carlos Quispe Ramos"]
    assert {h["documento_enmascarado"] for h in homonimos} == {"****2222", "****9999"}
    lucia_disp = next(d for d in disponibles if d["id"] == str(doc_pend.personal.id))
    assert lucia_disp["estado"] == "pendiente"

    # Asignar Julio titular de Matemática en 3.° B y Lucía (pendiente) en Comunicación
    assert (
        admin.patch(
            ASIGNACIONES,
            json={"seccion_id": sec_b_id, "asignatura": "Matemática", "titular_id": str(doc_julio.personal.id)},
            headers=IP,
        ).status_code
        == 200
    )
    assert (
        admin.patch(
            ASIGNACIONES,
            json={"seccion_id": sec_b_id, "asignatura": "Comunicación", "titular_id": str(doc_pend.personal.id)},
            headers=IP,
        ).status_code
        == 200
    )

    # Caso B3: auxiliar como titular o suplente -> 422
    assert (
        admin.patch(
            ASIGNACIONES,
            json={"seccion_id": sec_c_id, "asignatura": "Comunicación", "titular_id": str(aux_hector.personal.id)},
            headers=IP,
        ).status_code
        == 422
    )
    # Caso B4: mismo docente como titular y suplente -> 422
    assert (
        admin.patch(
            ASIGNACIONES,
            json={
                "seccion_id": sec_b_id,
                "asignatura": "Matemática",
                "suplente_id": str(doc_julio.personal.id),
            },
            headers=IP,
        ).status_code
        == 422
    )

    # Caso E1: bloquear a Julio -> sale de disponibles, 3.° B marca Tutor(a) bloqueado y Matemática Docente bloqueado
    r_blq = admin.patch(
        f"/api/v1/personas/cuentas/{doc_julio.persona.id}/estado",
        json={"estado": "bloqueada"},
        headers=IP,
    )
    assert r_blq.status_code == 200
    r_list_blq = admin.get(SECCIONES, params={"nivel": "Secundaria", "grado": 3}).json()
    assert str(doc_julio.personal.id) not in {d["id"] for d in r_list_blq["docentes_disponibles"]}
    sec_b_blq = next(s for s in r_list_blq["secciones"] if s["id"] == sec_b_id)
    assert sec_b_blq["alerta"] == "Tutor(a) bloqueado"

    plana_blq = admin.get(ASIGNACIONES, params={"seccion_id": sec_b_id}).json()
    assert str(doc_julio.personal.id) not in {d["id"] for d in plana_blq["docentes_disponibles"]}
    mat_blq = next(a for a in plana_blq["asignaciones"] if a["asignatura"] == "Matemática")
    assert mat_blq["alerta"] == "Docente bloqueado"
    assert plana_blq["alertas_pendientes"] == 1

    # Desbloquear a Julio -> desaparecen las alertas
    r_act = admin.patch(
        f"/api/v1/personas/cuentas/{doc_julio.persona.id}/estado",
        json={"estado": "activa"},
        headers=IP,
    )
    assert r_act.status_code == 200
    secciones_ok = admin.get(SECCIONES, params={"nivel": "Secundaria", "grado": 3}).json()["secciones"]
    sec_b_ok = next(s for s in secciones_ok if s["id"] == sec_b_id)
    assert sec_b_ok["alerta"] is None
    plana_ok = admin.get(ASIGNACIONES, params={"seccion_id": sec_b_id}).json()
    assert plana_ok["alertas_pendientes"] == 0

    # Caso C11: sección 3.° C vacía pero con RegistroAsistencia -> DELETE responde 409, nunca 500
    sesion_bd.add(
        RegistroAsistencia(
            estudianteId=est.estudiante.id,
            seccionId=uuid.UUID(sec_c_id),
            fecha=date(2026, 4, 15),
            codigo="p",
            registradoPorId=aux_hector.personal.id,
        )
    )
    sesion_bd.flush()
    eventos_antes_del = len(list(sesion_bd.scalars(select(EventoAuditoria))))

    r_del_hist = admin.delete(f"{SECCIONES}/{sec_c_id}", headers=IP)
    assert r_del_hist.status_code == 409
    assert "historial" in r_del_hist.json()["detail"].lower()
    assert sesion_bd.get(Seccion, uuid.UUID(sec_c_id)) is not None
    assert len(list(sesion_bd.scalars(select(EventoAuditoria)))) == eventos_antes_del

    # Verificar que la auditoría de secciones y plana guardó nombres humanos, nunca UUIDs crudos
    eventos_asig = list(sesion_bd.scalars(select(EventoAuditoria).where(EventoAuditoria.tipo == "Asignación")))
    assert any(
        ev.valorNuevo == {"texto": "Creada · tutor(a) Carlos Quispe Ramos"} for ev in eventos_asig
    )
    assert any(ev.valorNuevo == {"texto": "Julio Gamboa Rojas"} for ev in eventos_asig)
    assert all(str(doc_julio.personal.id) not in str(ev.valorNuevo or "") for ev in eventos_asig)
