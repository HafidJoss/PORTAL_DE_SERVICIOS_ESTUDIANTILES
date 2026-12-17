# Spec: matriculas · Requirement: Persistencia de nómina vigente y permisos de Secretaría Académica (RF21, RF18, AC04)
"""Pruebas de contrato e integración HTTP de matrículas y nómina por sección sobre PostgreSQL."""

import uuid
from dataclasses import dataclass
from datetime import date
from types import SimpleNamespace

import pytest
from sqlalchemy.orm import Session

from app.core.database import obtener_sesion_bd
from app.main import crear_app
from app.modules.auditoria.repository import RepositorioAuditoriaBD
from app.modules.institucion.exceptions import SeccionConEstudiantesError
from app.modules.institucion.models import AnioLectivo, Seccion
from app.modules.institucion.reglas import validar_eliminacion_seccion
from app.modules.matriculas.dependencies import obtener_servicio_matriculas
from app.modules.matriculas.models import Matricula
from app.modules.matriculas.repository import RepositorioMatriculasBD
from app.modules.matriculas.service import OcupacionMatriculasBD, ServicioMatriculas
from tests.conftest import crear_app_prueba, crear_cliente, iniciar_sesion
from tests.fabricas import CONTRASENA_PRUEBA, crear_cuenta, vincular_apoderado


@dataclass
class _MatriculaMem:
    id: uuid.UUID
    estudianteId: uuid.UUID
    anioLectivoId: uuid.UUID
    seccionId: uuid.UUID | None
    nivel: str
    grado: int
    estado: str = "activo"
    observacion: str | None = None


@dataclass
class _SeccionMem:
    id: uuid.UUID
    nivel: str
    grado: int
    letra: str
    nombre: str
    tutor_nombre: str


@dataclass
class _EstudianteMem:
    estudiante_id: uuid.UUID
    nombre_completo: str
    documento: str
    codigo_siagie: str
    apoderado_principal: str


class _RepoMem:
    def __init__(self, items: list[_MatriculaMem]) -> None:
        self.items = items

    def listar_pool(self, anio_lectivo_id: uuid.UUID) -> list[_MatriculaMem]:
        return [m for m in self.items if m.anioLectivoId == anio_lectivo_id and m.seccionId is None]

    def listar_por_seccion(self, seccion_id: uuid.UUID) -> list[_MatriculaMem]:
        return [m for m in self.items if m.seccionId == seccion_id]

    def obtener_por_estudiante_y_anio(
        self, estudiante_id: uuid.UUID, anio_lectivo_id: uuid.UUID
    ) -> _MatriculaMem | None:
        return next(
            (m for m in self.items if m.estudianteId == estudiante_id and m.anioLectivoId == anio_lectivo_id),
            None,
        )

    def obtener_activas_por_estudiantes(
        self, estudiante_ids: list[uuid.UUID], anio_lectivo_id: uuid.UUID
    ) -> list[_MatriculaMem]:
        ids = set(estudiante_ids)
        return [
            m
            for m in self.items
            if m.estudianteId in ids and m.anioLectivoId == anio_lectivo_id and m.estado == "activo"
        ]

    def contar_en_seccion(self, seccion_id: uuid.UUID) -> int:
        return sum(1 for m in self.items if m.seccionId == seccion_id)

    def contar_por_secciones(self, seccion_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
        return {sid: self.contar_en_seccion(sid) for sid in seccion_ids}

    def guardar(self, matricula: _MatriculaMem) -> _MatriculaMem:
        return matricula


class _InstitucionMem:
    def __init__(self, anio_id: uuid.UUID, secciones: list[_SeccionMem]) -> None:
        self._anio_id = anio_id
        self._secciones = {s.id: s for s in secciones}

    def obtener_anio_vigente(self):
        return SimpleNamespace(id=self._anio_id)

    def buscar_anio_vigente(self):
        return self.obtener_anio_vigente()

    def obtener_info_seccion(self, seccion_id: uuid.UUID) -> _SeccionMem | None:
        return self._secciones.get(seccion_id)

    def listar_info_secciones_grado(
        self, anio_lectivo_id: uuid.UUID, nivel_etiqueta: str, grado: int
    ) -> list[_SeccionMem]:
        del anio_lectivo_id
        return [s for s in self._secciones.values() if s.nivel == nivel_etiqueta and s.grado == grado]

    def obtener_info_secciones_por_ids(self, seccion_ids: list[uuid.UUID]) -> dict[uuid.UUID, _SeccionMem]:
        return {sid: self._secciones[sid] for sid in seccion_ids if sid in self._secciones}

    def secciones_de_docente(self, personal_id: uuid.UUID) -> list[str]:
        del personal_id
        return []


class _PersonasMem:
    def __init__(self, mapa: dict[uuid.UUID, _EstudianteMem]) -> None:
        self._mapa = mapa

    def datos_estudiantes(self, estudiante_ids: list[uuid.UUID]) -> dict[uuid.UUID, _EstudianteMem]:
        return {eid: self._mapa[eid] for eid in estudiante_ids if eid in self._mapa}


class _AuditoriaMem:
    def __init__(self) -> None:
        self.eventos: list[dict] = []

    def registrar(self, **kwargs) -> None:
        self.eventos.append(kwargs)


def _escenario_http(rol: str):
    anio_id = uuid.uuid4()
    sec_1p = _SeccionMem(uuid.uuid4(), "Secundaria", 1, "P", "1.° P", "Ana Salazar")
    sec_3a = _SeccionMem(uuid.uuid4(), "Secundaria", 3, "A", "3.° A", "Luis Paredes")
    sec_3b = _SeccionMem(uuid.uuid4(), "Secundaria", 3, "B", "3.° B", "Julio Gamboa")

    est_1 = uuid.uuid4()
    est_4 = uuid.uuid4()
    est_3b = uuid.uuid4()

    repo = _RepoMem(
        [
            _MatriculaMem(uuid.uuid4(), est_1, anio_id, None, "secundaria", 1),
            _MatriculaMem(uuid.uuid4(), est_4, anio_id, None, "secundaria", 4),
            _MatriculaMem(uuid.uuid4(), est_3b, anio_id, sec_3b.id, "secundaria", 3),
        ]
    )
    personas = _PersonasMem(
        {
            est_1: _EstudianteMem(est_1, "Prado Infanzón, Thiago", "74500111", "05121048291001", "Prado, Teresa"),
            est_4: _EstudianteMem(est_4, "Torres Ore, Josué", "74500222", "05121048291005", "Torres, Marcos"),
            est_3b: _EstudianteMem(est_3b, "Quispe Huamán, Luis", "72458193", "05123487210042", "Huamán, Rosa"),
        }
    )
    auditoria = _AuditoriaMem()
    servicio = ServicioMatriculas(
        repositorio=repo,
        institucion=_InstitucionMem(anio_id, [sec_1p, sec_3a, sec_3b]),
        personas=personas,
        auditoria=auditoria,
        resolver_nombre_actor=lambda _actor: "Elena Vargas Quispe",
    )
    app = crear_app_prueba(rol=rol)
    app.dependency_overrides[obtener_servicio_matriculas] = lambda: servicio
    return SimpleNamespace(
        client=crear_cliente(app),
        auditoria=auditoria,
        sec_1p=sec_1p,
        sec_3a=sec_3a,
        sec_3b=sec_3b,
        est_1=est_1,
        est_4=est_4,
        est_3b=est_3b,
    )


@pytest.mark.parametrize("rol", ["administrador", "secretariaAcademica"])
def test_matriculas_permite_flujo_completo_a_administrador_y_secretaria(rol: str) -> None:
    esc = _escenario_http(rol)

    r_pool = esc.client.get("/api/v1/matriculas/sin-seccion")
    assert r_pool.status_code == 200
    assert r_pool.json()["total"] == 2

    # Grado incompatible (4.° -> 1.° P) rechaza 422
    r_bad = esc.client.post(
        "/api/v1/matriculas/asignar",
        json={"estudiante_id": str(esc.est_4), "seccion_id": str(esc.sec_1p.id)},
    )
    assert r_bad.status_code == 422
    assert r_bad.headers["content-type"].startswith("application/problem+json")

    # Grado compatible (1.° -> 1.° P) asigna y audita
    r_ok = esc.client.post(
        "/api/v1/matriculas/asignar",
        json={"estudiante_id": str(esc.est_1), "seccion_id": str(esc.sec_1p.id)},
    )
    assert r_ok.status_code == 200
    assert r_ok.json()["total"] == 1
    assert r_ok.json()["estudiantes"][0]["estado"] == "Activo"

    assert esc.client.get("/api/v1/matriculas/sin-seccion").json()["total"] == 1
    nomina_3b = esc.client.get(f"/api/v1/matriculas/secciones/{esc.sec_3b.id}/estudiantes")
    assert nomina_3b.status_code == 200
    assert nomina_3b.json()["estudiantes"][0]["resumen"]["tutor"] == "Julio Gamboa"

    # Cambiar estado a Trasladado
    r_est = esc.client.patch(
        f"/api/v1/matriculas/estudiantes/{esc.est_3b}/estado",
        json={"seccion_id": str(esc.sec_3b.id), "estado": "Trasladado"},
    )
    assert r_est.status_code == 200
    assert r_est.json()["estudiantes"][0]["estado"] == "Trasladado"

    # Mover a otra sección del mismo grado (3.° B -> 3.° A)
    r_mov = esc.client.patch(
        f"/api/v1/matriculas/estudiantes/{esc.est_3b}/mover",
        json={"seccion_origen_id": str(esc.sec_3b.id), "seccion_destino_id": str(esc.sec_3a.id)},
    )
    assert r_mov.status_code == 200
    assert r_mov.json()["seccion_destino_id"] == str(esc.sec_3a.id)

    # Retirar al pool (__pool)
    r_retiro = esc.client.patch(
        f"/api/v1/matriculas/estudiantes/{esc.est_3b}/mover",
        json={"seccion_origen_id": str(esc.sec_3a.id), "seccion_destino_id": "__pool"},
    )
    assert r_retiro.status_code == 200
    assert r_retiro.json()["seccion_destino_id"] == "__pool"
    assert esc.auditoria.eventos[-1]["despues"] == "Sin sección"


@pytest.mark.parametrize("rol", ["direccion", "docente", "auxiliar", "apoderado", "estudiante"])
def test_matriculas_rechaza_403_para_roles_no_autorizados(rol: str) -> None:
    esc = _escenario_http(rol)

    assert esc.client.get("/api/v1/matriculas/sin-seccion").status_code == 403
    assert esc.client.get(f"/api/v1/matriculas/secciones/{esc.sec_3b.id}/estudiantes").status_code == 403
    assert (
        esc.client.post(
            "/api/v1/matriculas/asignar",
            json={"estudiante_id": str(esc.est_1), "seccion_id": str(esc.sec_1p.id)},
        ).status_code
        == 403
    )
    assert (
        esc.client.patch(
            f"/api/v1/matriculas/estudiantes/{esc.est_3b}/mover",
            json={"seccion_origen_id": str(esc.sec_3b.id), "seccion_destino_id": "__pool"},
        ).status_code
        == 403
    )
    assert (
        esc.client.patch(
            f"/api/v1/matriculas/estudiantes/{esc.est_3b}/estado",
            json={"seccion_id": str(esc.sec_3b.id), "estado": "Retirado"},
        ).status_code
        == 403
    )


def test_matriculas_rechaza_401_sin_sesion_y_404_ante_uuid_invalido() -> None:
    app = crear_app()

    def _sesion_inactiva():
        yield None

    app.dependency_overrides[obtener_sesion_bd] = _sesion_inactiva
    client_anon = crear_cliente(app)
    assert client_anon.get("/api/v1/matriculas/sin-seccion").status_code == 401

    esc = _escenario_http("secretariaAcademica")
    r_404 = esc.client.get("/api/v1/matriculas/secciones/no-es-uuid/estudiantes")
    assert r_404.status_code == 404
    assert r_404.headers["content-type"].startswith("application/problem+json")


def _preparar_bd_matriculas(sesion_bd: Session):
    crear_cuenta(
        sesion_bd,
        rol="secretariaAcademica",
        documento="41223344",
        nombres="Elena",
        apellidos="Vargas Quispe",
    )
    crear_cuenta(
        sesion_bd,
        rol="administrador",
        documento="10456723",
        nombres="Marco",
        apellidos="Ayala Sulca",
    )
    tutor = crear_cuenta(
        sesion_bd,
        rol="docente",
        documento="20112233",
        nombres="Julio",
        apellidos="Gamboa Rojas",
    )
    apoderado = crear_cuenta(
        sesion_bd,
        rol="apoderado",
        documento="30112233",
        nombres="Rosa",
        apellidos="Huamán Ccori",
    )
    est_1 = crear_cuenta(
        sesion_bd,
        rol="estudiante",
        documento="74500111",
        nombres="Thiago",
        apellidos="Prado Infanzón",
        codigo_siagie="05121048291001",
    )
    est_4 = crear_cuenta(
        sesion_bd,
        rol="estudiante",
        documento="74500222",
        nombres="Josué",
        apellidos="Torres Ore",
        codigo_siagie="05121048291005",
    )
    vincular_apoderado(sesion_bd, apoderado, est_1)

    anio = AnioLectivo(
        anio=2026,
        fechaInicio=date(2026, 3, 2),
        fechaFin=date(2026, 12, 18),
        vigente=True,
    )
    sesion_bd.add(anio)
    sesion_bd.flush()

    assert tutor.personal is not None
    sec_1p = Seccion(anioLectivoId=anio.id, nivel="secundaria", grado=1, letra="P", tutorId=tutor.personal.id)
    sec_1a = Seccion(anioLectivoId=anio.id, nivel="secundaria", grado=1, letra="A", tutorId=tutor.personal.id)
    sesion_bd.add_all([sec_1p, sec_1a])
    sesion_bd.flush()

    assert est_1.estudiante is not None
    assert est_4.estudiante is not None
    m_1 = Matricula(
        estudianteId=est_1.estudiante.id,
        anioLectivoId=anio.id,
        seccionId=None,
        nivel="secundaria",
        grado=1,
        observacion="Va a 1.° de Secundaria · Traslado",
    )
    m_4 = Matricula(
        estudianteId=est_4.estudiante.id,
        anioLectivoId=anio.id,
        seccionId=None,
        nivel="secundaria",
        grado=4,
    )
    sesion_bd.add_all([m_1, m_4])
    sesion_bd.flush()

    return SimpleNamespace(
        anio=anio,
        sec_1p=sec_1p,
        sec_1a=sec_1a,
        est_1=est_1.estudiante,
        est_4=est_4.estudiante,
    )


@pytest.mark.integracion
def test_flujo_completo_matriculas_en_postgresql_con_secretaria_y_auditoria(app_bd, sesion_bd: Session) -> None:
    esc = _preparar_bd_matriculas(sesion_bd)
    secretaria = crear_cliente(app_bd)
    assert iniciar_sesion(secretaria, "41223344", CONTRASENA_PRUEBA).status_code == 200

    # Pool inicial
    r_pool = secretaria.get("/api/v1/matriculas/sin-seccion")
    assert r_pool.status_code == 200
    assert r_pool.json()["total"] == 2

    # Grado incompatible -> 422
    assert (
        secretaria.post(
            "/api/v1/matriculas/asignar",
            json={"estudiante_id": str(esc.est_4.id), "seccion_id": str(esc.sec_1p.id)},
        ).status_code
        == 422
    )

    # Asignar compatible (1.° -> 1.° P)
    r_asig = secretaria.post(
        "/api/v1/matriculas/asignar",
        json={"estudiante_id": str(esc.est_1.id), "seccion_id": str(esc.sec_1p.id)},
    )
    assert r_asig.status_code == 200
    nomina = r_asig.json()
    assert nomina["total"] == 1
    assert nomina["estudiantes"][0]["resumen"]["apoderado"] == "Rosa Huamán Ccori"
    assert nomina["estudiantes"][0]["resumen"]["tutor"] == "Julio Gamboa Rojas"

    # Ocupación real bloquea eliminación de sección 1.° P
    ocupacion = OcupacionMatriculasBD().contar_en_seccion(sesion_bd, esc.sec_1p.id)
    assert ocupacion == 1
    with pytest.raises(SeccionConEstudiantesError):
        validar_eliminacion_seccion(ocupacion)

    # Cambiar estado -> Trasladado
    r_est = secretaria.patch(
        f"/api/v1/matriculas/estudiantes/{esc.est_1.id}/estado",
        json={"seccion_id": str(esc.sec_1p.id), "estado": "Trasladado"},
    )
    assert r_est.status_code == 200
    assert r_est.json()["estudiantes"][0]["estado"] == "Trasladado"

    # Mover 1.° P -> 1.° A
    r_mov = secretaria.patch(
        f"/api/v1/matriculas/estudiantes/{esc.est_1.id}/mover",
        json={"seccion_origen_id": str(esc.sec_1p.id), "seccion_destino_id": str(esc.sec_1a.id)},
    )
    assert r_mov.status_code == 200

    # Retirar a __pool
    r_ret = secretaria.patch(
        f"/api/v1/matriculas/estudiantes/{esc.est_1.id}/mover",
        json={"seccion_origen_id": str(esc.sec_1a.id), "seccion_destino_id": "__pool"},
    )
    assert r_ret.status_code == 200

    repo_mat = RepositorioMatriculasBD(sesion_bd)
    assert len(repo_mat.listar_pool(esc.anio.id)) == 2
    assert repo_mat.contar_en_seccion(esc.sec_1p.id) == 0

    eventos = RepositorioAuditoriaBD(sesion_bd).listar(tipo="Asignación")
    assert len(eventos) == 4
    assert all(ev.rol == "Secretaría Académica" for ev in eventos)
    assert all(ev.usuarioNombre == "Elena Vargas Quispe" for ev in eventos)


@pytest.mark.integracion
@pytest.mark.parametrize("documento", ["20112233", "30112233", "74500111"])
def test_bd_rechaza_403_a_docente_apoderado_y_estudiante(app_bd, sesion_bd: Session, documento: str) -> None:
    esc = _preparar_bd_matriculas(sesion_bd)
    cliente = crear_cliente(app_bd)
    assert iniciar_sesion(cliente, documento, CONTRASENA_PRUEBA).status_code == 200

    assert cliente.get("/api/v1/matriculas/sin-seccion").status_code == 403
    assert cliente.get(f"/api/v1/matriculas/secciones/{esc.sec_1p.id}/estudiantes").status_code == 403
    assert (
        cliente.post(
            "/api/v1/matriculas/asignar",
            json={"estudiante_id": str(esc.est_1.id), "seccion_id": str(esc.sec_1p.id)},
        ).status_code
        == 403
    )


@pytest.mark.integracion
def test_bd_registrar_matricula_y_sin_matricula_flujo_completo_errores_y_auditoria(
    app_bd, sesion_bd: Session
) -> None:
    esc = _preparar_bd_matriculas(sesion_bd)
    crear_cuenta(sesion_bd, rol="direccion", documento="09871245", nombres="Gloria", apellidos="Mendoza Yupanqui")
    crear_cuenta(sesion_bd, rol="auxiliar", documento="20045671", nombres="Héctor", apellidos="Palomino Ayala")

    # Estudiante nuevo creado desde Cuentas (sin ficha ni matrícula)
    admin = crear_cliente(app_bd)
    assert iniciar_sesion(admin, "10456723", CONTRASENA_PRUEBA).status_code == 200
    creada_ana = admin.post(
        "/api/v1/personas/cuentas",
        json={"nombre": "Ana Alumna Uno", "dni": "75000301", "rol": "Estudiante"},
    )
    assert creada_ana.status_code == 201
    ana_persona_id = creada_ana.json()["cuenta"]["id"]

    # Estudiante con ficha de año anterior (sin matrícula en 2026)
    carlos = crear_cuenta(
        sesion_bd,
        rol="estudiante",
        documento="75000302",
        nombres="Carlos",
        apellidos="Retornante Dos",
        codigo_siagie="05123487210302",
    )

    # Cuenta de apoderado (para probar 422 al intentar matricular otro rol)
    apo_creado = admin.post(
        "/api/v1/personas/cuentas",
        json={"nombre": "Pedro Apoderado Uno", "dni": "45000303", "rol": "Apoderado"},
    )
    assert apo_creado.status_code == 201
    pedro_persona_id = apo_creado.json()["cuenta"]["id"]

    secretaria = crear_cliente(app_bd)
    assert iniciar_sesion(secretaria, "41223344", CONTRASENA_PRUEBA).status_code == 200

    # GET /sin-matricula incluye Ana (sin ficha) y Carlos (con ficha) en orden alfabético
    r_sin = secretaria.get("/api/v1/matriculas/sin-matricula")
    assert r_sin.status_code == 200
    body_sin = r_sin.json()
    assert body_sin["total"] == 2
    assert body_sin["anio"] == 2026
    assert [(e["nombre"], e["codigo_siagie"]) for e in body_sin["estudiantes"]] == [
        ("Ana Alumna Uno", None),
        ("Carlos Retornante Dos", "05123487210302"),
    ]

    # Formato inválido (422), grado fuera de rango (422), otro rol (422), código ajeno (409)
    assert (
        secretaria.post(
            "/api/v1/matriculas/matriculas",
            json={"persona_id": ana_persona_id, "codigo_siagie": "12345", "nivel": "Secundaria", "grado": 1},
        ).status_code
        == 422
    )
    assert (
        secretaria.post(
            "/api/v1/matriculas/matriculas",
            json={"persona_id": ana_persona_id, "codigo_siagie": "05123487210301", "nivel": "Secundaria", "grado": 6},
        ).status_code
        == 422
    )
    assert (
        secretaria.post(
            "/api/v1/matriculas/matriculas",
            json={"persona_id": pedro_persona_id, "codigo_siagie": "05123487210399", "nivel": "Secundaria", "grado": 1},
        ).status_code
        == 422
    )
    assert (
        secretaria.post(
            "/api/v1/matriculas/matriculas",
            json={"persona_id": ana_persona_id, "codigo_siagie": "05121048291001", "nivel": "Secundaria", "grado": 1},
        ).status_code
        == 409
    )

    # Registro exitoso de Ana por Secretaría con IP -> 201, entra a sin-seccion y se asigna a 1.° P
    r_mat = secretaria.post(
        "/api/v1/matriculas/matriculas",
        json={"persona_id": ana_persona_id, "codigo_siagie": "05123487210301", "nivel": "Secundaria", "grado": 1},
        headers={"X-Forwarded-For": "181.65.22.14"},
    )
    assert r_mat.status_code == 201
    ana_est_id = r_mat.json()["id"]
    assert r_mat.json()["codigo"] == "05123487210301"

    pool_ids = {e["id"] for e in secretaria.get("/api/v1/matriculas/sin-seccion").json()["estudiantes"]}
    assert ana_est_id in pool_ids
    assert [e["persona_id"] for e in secretaria.get("/api/v1/matriculas/sin-matricula").json()["estudiantes"]] == [
        str(carlos.persona.id)
    ]

    # Matrícula repetida -> 409
    assert (
        secretaria.post(
            "/api/v1/matriculas/matriculas",
            json={"persona_id": ana_persona_id, "codigo_siagie": "05123487210301", "nivel": "Secundaria", "grado": 1},
        ).status_code
        == 409
    )

    # Ficha existente con código distinto -> 409; con el mismo código -> 201
    assert (
        secretaria.post(
            "/api/v1/matriculas/matriculas",
            json={
                "persona_id": str(carlos.persona.id),
                "codigo_siagie": "05123487210999",
                "nivel": "Secundaria",
                "grado": 1,
            },
        ).status_code
        == 409
    )
    r_carlos = secretaria.post(
        "/api/v1/matriculas/matriculas",
        json={
            "persona_id": str(carlos.persona.id),
            "codigo_siagie": "05123487210302",
            "nivel": "Secundaria",
            "grado": 1,
        },
    )
    assert r_carlos.status_code == 201
    assert r_carlos.json()["id"] == str(carlos.estudiante.id)

    # Asignar a Ana a 1.° P usando la operación existente
    assert (
        secretaria.post(
            "/api/v1/matriculas/asignar",
            json={"estudiante_id": ana_est_id, "seccion_id": str(esc.sec_1p.id)},
        ).status_code
        == 200
    )

    # Auditoría de POST /matriculas/matriculas (tarea 4.2)
    eventos = RepositorioAuditoriaBD(sesion_bd).listar(tipo="Asignación")
    ev_ana = next(e for e in eventos if e.entidad == "Ana Alumna Uno" and e.valorAnterior == {"texto": "Sin matrícula"})
    assert ev_ana.rol == "Secretaría Académica"
    assert ev_ana.usuarioNombre == "Elena Vargas Quispe"
    assert str(ev_ana.ipOrigen) == "181.65.22.14"
    assert ev_ana.valorNuevo == {"texto": "Matriculada en 1.° de Secundaria 2026"}
    assert ev_ana.ocurridoEn is not None

    # 403 para dirección, docente, auxiliar, apoderado y estudiante
    for doc_no in ("09871245", "20112233", "20045671", "30112233", "74500111"):
        cli_no = crear_cliente(app_bd)
        assert iniciar_sesion(cli_no, doc_no, CONTRASENA_PRUEBA).status_code == 200
        assert cli_no.get("/api/v1/matriculas/sin-matricula").status_code == 403
        assert (
            cli_no.post(
                "/api/v1/matriculas/matriculas",
                json={
                    "persona_id": ana_persona_id,
                    "codigo_siagie": "05123487210301",
                    "nivel": "Secundaria",
                    "grado": 1,
                },
            ).status_code
            == 403
        )


@pytest.mark.integracion
def test_bd_registrar_matricula_y_sin_matricula_sin_anio_vigente_devuelven_404_sin_anio_lectivo(
    app_bd, sesion_bd: Session
) -> None:
    crear_cuenta(sesion_bd, rol="administrador", documento="10456723", nombres="Marco", apellidos="Ayala Sulca")
    admin = crear_cliente(app_bd)
    assert iniciar_sesion(admin, "10456723", CONTRASENA_PRUEBA).status_code == 200
    creada = admin.post(
        "/api/v1/personas/cuentas",
        json={"nombre": "Ana Sin Anio", "dni": "75000401", "rol": "Estudiante"},
    )
    persona_id = creada.json()["cuenta"]["id"]

    r_sin = admin.get("/api/v1/matriculas/sin-matricula")
    assert r_sin.status_code == 404
    assert r_sin.json()["type"].endswith("/sin-anio-lectivo")

    r_post = admin.post(
        "/api/v1/matriculas/matriculas",
        json={"persona_id": persona_id, "codigo_siagie": "05123487210401", "nivel": "Secundaria", "grado": 1},
    )
    assert r_post.status_code == 404
    assert r_post.json()["type"].endswith("/sin-anio-lectivo")


@pytest.mark.integracion
def test_bd_verificacion_integrada_desde_base_vacia_cuentas_matricula_seccion_vinculo_y_bitacora(
    app_bd, sesion_bd: Session
) -> None:
    """Escenario 6.1: base vacía -> año 2026 -> cuentas -> matricular -> sección -> vínculo -> bitácora."""
    from app.modules.identidad.models import AvisoPrivacidad
    from app.modules.institucion.models import Asignatura

    sesion_bd.add(
        AvisoPrivacidad(
            numeroVersion="2026.1",
            vigenteDesde=date(2026, 1, 1),
            contenido="Aviso de privacidad de prueba.",
        )
    )
    sesion_bd.add(Asignatura(nombre="Matemática", nivel="secundaria", activa=True))
    crear_cuenta(sesion_bd, rol="administrador", documento="10456723", nombres="Marco", apellidos="Ayala Sulca")
    doc_tutor = crear_cuenta(sesion_bd, rol="docente", documento="41257836", nombres="Julio", apellidos="Gamboa Rojas")
    aux_sec = crear_cuenta(
        sesion_bd, rol="auxiliar", documento="20045671", nombres="Héctor", apellidos="Palomino Ayala"
    )
    assert doc_tutor.personal is not None and aux_sec.personal is not None
    sesion_bd.flush()

    admin = crear_cliente(app_bd)
    assert iniciar_sesion(admin, "10456723", CONTRASENA_PRUEBA).status_code == 200

    # 0. Abrir año lectivo 2026 y crear sección 1.° A de Secundaria
    r_anio = admin.post(
        "/api/v1/institucion/anios-lectivos",
        json={
            "anio": 2026,
            "trimestres": [
                {"numero": 1, "fecha_inicio": "2026-03-02", "fecha_fin": "2026-05-29"},
                {"numero": 2, "fecha_inicio": "2026-06-08", "fecha_fin": "2026-09-11"},
                {"numero": 3, "fecha_inicio": "2026-09-21", "fecha_fin": "2026-12-18"},
            ],
        },
    )
    assert r_anio.status_code == 201
    r_sec = admin.post(
        "/api/v1/institucion/secciones",
        json={
            "nivel": "Secundaria",
            "grado": 1,
            "letra": "A",
            "tutor_id": str(doc_tutor.personal.id),
            "auxiliar_id": str(aux_sec.personal.id),
        },
    )
    assert r_sec.status_code == 201
    seccion_id = r_sec.json()["id"]

    # 1. Crear desde Cuentas un estudiante y un apoderado (pendientes, con código de activación)
    r_est_cta = admin.post(
        "/api/v1/personas/cuentas",
        json={"nombre": "Lucía Estudiante Nueva", "dni": "76001122", "rol": "Estudiante"},
    )
    assert r_est_cta.status_code == 201
    est_persona_id = r_est_cta.json()["cuenta"]["id"]
    cod_est = r_est_cta.json()["codigo_activacion"]

    r_apo_cta = admin.post(
        "/api/v1/personas/cuentas",
        json={"nombre": "Jorge Apoderado Nuevo", "dni": "46001122", "rol": "Apoderado"},
    )
    assert r_apo_cta.status_code == 201
    apo_persona_id = r_apo_cta.json()["cuenta"]["id"]
    cod_apo = r_apo_cta.json()["codigo_activacion"]

    # 2. Matricular al estudiante
    r_mat = admin.post(
        "/api/v1/matriculas/matriculas",
        json={
            "persona_id": est_persona_id,
            "codigo_siagie": "05123487210901",
            "nivel": "Secundaria",
            "grado": 1,
        },
    )
    assert r_mat.status_code == 201
    est_id = r_mat.json()["id"]

    # 3. Asignarlo a 1.° A desde Sin sección
    r_asig = admin.post(
        "/api/v1/matriculas/asignar",
        json={"estudiante_id": est_id, "seccion_id": seccion_id},
    )
    assert r_asig.status_code == 200

    # 4. Vincular al apoderado
    r_vinc = admin.post(
        f"/api/v1/personas/cuentas/{apo_persona_id}/vinculos",
        json={"estudiante_persona_id": est_persona_id, "parentesco": "Padre", "es_principal": True},
    )
    assert r_vinc.status_code == 201

    # Activar ambas cuentas e iniciar sesión
    cli_est = crear_cliente(app_bd)
    assert (
        cli_est.post(
            "/api/v1/identidad/activar",
            json={
                "dni": "76001122",
                "codigo_activacion": cod_est,
                "nueva_contrasena": CONTRASENA_PRUEBA,
                "acepta_privacidad": True,
            },
        ).status_code
        == 200
    )
    assert iniciar_sesion(cli_est, "76001122", CONTRASENA_PRUEBA).status_code == 200
    sesion_est = cli_est.get("/api/v1/identidad/sesion").json()["usuario"]
    assert sesion_est["grado_seccion"] == "1.° A"
    cursos_est = cli_est.get(f"/api/v1/seguimiento/estudiantes/{est_id}/cursos")
    assert cursos_est.status_code == 200
    assert cursos_est.json()["grado_seccion"] == "1.° A"
    assert len(cursos_est.json()["cursos"]) >= 1

    cli_apo = crear_cliente(app_bd)
    assert (
        cli_apo.post(
            "/api/v1/identidad/activar",
            json={
                "dni": "46001122",
                "codigo_activacion": cod_apo,
                "nueva_contrasena": CONTRASENA_PRUEBA,
                "acepta_privacidad": True,
            },
        ).status_code
        == 200
    )
    assert iniciar_sesion(cli_apo, "46001122", CONTRASENA_PRUEBA).status_code == 200
    sesion_apo = cli_apo.get("/api/v1/identidad/sesion").json()["usuario"]
    assert [h["estudiante_id"] for h in sesion_apo["hijos_vinculados"]] == [est_id]
    assert sesion_apo["hijos_vinculados"][0]["grado_seccion"] == "1.° A"

    # Bitácora muestra los eventos Asignación y Cuenta
    bitacora = admin.get("/api/v1/auditoria/eventos").json()["eventos"]
    tipos = {e["tipo"] for e in bitacora}
    assert {"Asignación", "Cuenta"} <= tipos
    assert any(
        e["tipo"] == "Asignación" and e["despues"] == "Matriculada en 1.° de Secundaria 2026"
        for e in bitacora
    )
    assert any(
        e["tipo"] == "Cuenta" and e["despues"] == "Vinculado (Padre, principal)" for e in bitacora
    )
