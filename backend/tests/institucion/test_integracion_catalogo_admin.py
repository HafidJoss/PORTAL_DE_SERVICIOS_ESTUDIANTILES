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
from app.modules.institucion.models import AnioLectivo, Asignatura, Competencia, Seccion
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

    def listar_asignaturas(self, *, nivel=None):
        return [a for a in self.asignaturas if nivel is None or a.nivel == nivel]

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
    doc1 = PersonalActivo(uuid.uuid4(), uuid.uuid4(), "Prof. Julio Gamboa Rojas", "docente")
    doc2 = PersonalActivo(uuid.uuid4(), uuid.uuid4(), "Prof. Rosa Cárdenas Palomino", "docente")
    doc3 = PersonalActivo(uuid.uuid4(), uuid.uuid4(), "Prof. Miriam Huamaní Torres", "docente")
    doc4 = PersonalActivo(uuid.uuid4(), uuid.uuid4(), "Prof. Lucía Tineo Prado", "docente")
    aux1 = PersonalActivo(uuid.uuid4(), uuid.uuid4(), "Sr. Héctor Palomino Ayala", "auxiliar")
    aux2 = PersonalActivo(uuid.uuid4(), uuid.uuid4(), "Sra. Elena Rojas Najarro", "auxiliar")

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
    servicio = ServicioInstitucion(
        repo,
        auditoria=ServicioAuditoria(repo_aud),
        directorio=_DirectorioMem([doc1, doc2, doc3, doc4, aux1, aux2]),
        ocupacion=_OcupacionMem(s3b.id),
    )
    app = crear_app_prueba(rol=rol)
    app.dependency_overrides[obtener_servicio_institucion] = lambda: servicio
    return crear_cliente(app), repo_aud, s1p, s2a, s3b


def test_secciones_listar_crear_editar_y_eliminar_vacia_con_auditoria() -> None:
    client, repo_aud, s1p, _, s3b = _preparar_cliente_sin_bd()

    r_list = client.get(SECCIONES, params={"nivel": "Secundaria", "grado": 1})
    assert r_list.status_code == 200
    body = r_list.json()
    assert body["nivel"] == "Secundaria"
    assert body["grado"] == 1
    assert any(s["id"] == str(s1p.id) and s["cantidad_estudiantes"] == 0 for s in body["secciones"])
    assert len(body["letras_disponibles"]) >= 1

    letra_libre = body["letras_disponibles"][0]
    r_create = client.post(
        SECCIONES,
        json={
            "nivel": "Secundaria",
            "grado": 1,
            "letra": letra_libre,
            "tutor": "Prof. Julio Gamboa Rojas",
            "auxiliar": "Sr. Héctor Palomino Ayala",
        },
    )
    assert r_create.status_code == 201
    creada = r_create.json()
    assert creada["letra"] == letra_libre
    assert creada["cantidad_estudiantes"] == 0

    r_dup = client.post(
        SECCIONES,
        json={
            "nivel": "Secundaria",
            "grado": 1,
            "letra": letra_libre,
            "tutor": "Prof. Julio Gamboa Rojas",
            "auxiliar": "Sr. Héctor Palomino Ayala",
        },
    )
    assert r_dup.status_code == 409

    r_patch = client.patch(
        f"{SECCIONES}/{creada['id']}",
        json={"tutor": "Prof. Rosa Cárdenas Palomino", "auxiliar": "Sra. Elena Rojas Najarro"},
    )
    assert r_patch.status_code == 200
    assert r_patch.json()["tutor"] == "Prof. Rosa Cárdenas Palomino"

    assert client.delete(f"{SECCIONES}/{s3b.id}").status_code == 409

    r_del_ok = client.delete(f"{SECCIONES}/{creada['id']}")
    assert r_del_ok.status_code == 200
    assert r_del_ok.json()["eliminada"] is True

    assert any(e["valor_nuevo"] == {"texto": "Eliminada"} for e in repo_aud.eventos)
    assert any("Creada" in e["valor_nuevo"]["texto"] for e in repo_aud.eventos)


def test_asignaturas_cneb_y_asignaciones_docentes_con_alerta_licencia() -> None:
    client, repo_aud, _, s2a, _ = _preparar_cliente_sin_bd()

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
            "suplente": "Prof. Lucía Tineo Prado",
        },
    )
    assert r_upd.status_code == 200
    assert r_upd.json()["suplente"] == "Prof. Lucía Tineo Prado"
    assert not r_upd.json()["alerta"]
    assert repo_aud.eventos[0]["valor_nuevo"] == {"texto": "Prof. Lucía Tineo Prado"}


def test_uuid_invalido_en_secciones_o_asignaciones_responde_404() -> None:
    client, _, _, _, _ = _preparar_cliente_sin_bd()

    assert client.patch(f"{SECCIONES}/S3B", json={"tutor": "Prof. Julio Gamboa Rojas"}).status_code == 404
    assert client.delete(f"{SECCIONES}/S3B").status_code == 404
    assert client.get(ASIGNACIONES, params={"seccion_id": "no-uuid"}).status_code == 404


@pytest.mark.parametrize("rol", ["direccion", "secretariaAcademica", "docente", "auxiliar", "apoderado", "estudiante"])
def test_catalogo_rechaza_403_a_roles_no_administradores(rol: str) -> None:
    client, _, s1p, _, _ = _preparar_cliente_sin_bd(rol=rol)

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
    crear_cuenta(sesion_bd, rol="docente", documento="42257837", nombres="Miriam", apellidos="Huamaní Torres")
    crear_cuenta(sesion_bd, rol="docente", documento="43257838", nombres="Lucía", apellidos="Tineo Prado")
    aux1 = crear_cuenta(sesion_bd, rol="auxiliar", documento="44257839", nombres="Héctor", apellidos="Palomino Ayala")
    est = crear_cuenta(sesion_bd, rol="estudiante", documento="72458193", nombres="Camila", apellidos="Soto Ramos")
    assert doc1.personal is not None and aux1.personal is not None and est.estudiante is not None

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
                "tutor": "Miriam Huamaní Torres",
                "auxiliar": "Héctor Palomino Ayala",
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
                "titular": "Miriam Huamaní Torres",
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
                "suplente": "Lucía Tineo Prado",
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
