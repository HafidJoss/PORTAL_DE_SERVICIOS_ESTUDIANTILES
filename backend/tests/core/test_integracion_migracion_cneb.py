# Spec: base-de-datos · Requirement: Carga idempotente de datos de referencia oficiales del CNEB (RF03, ADR-001, ADR-010)  # noqa: E501
# Spec: base-de-datos · Requirement: Estado activo de las áreas curriculares (RF03, ADR-010)
"""Integración de las migraciones `0003` y `0004` del catálogo CNEB contra PostgreSQL 16 real.

Cada prueba usa una base propia dentro del mismo servidor, para no alterar la base compartida.
"""

import uuid
from collections.abc import Callable, Iterator
from datetime import date

import pytest
import sqlalchemy as sa
from alembic import command
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from migrations.datos.cneb_2016 import AREAS_CNEB, COMPETENCIAS_TRANSVERSALES
from tests.conftest import configuracion_alembic

pytestmark = pytest.mark.integracion

FabricaBd = Callable[[str], tuple[str, sa.Engine]]


@pytest.fixture
def base_nueva(url_bd_pruebas: str) -> Iterator[FabricaBd]:
    """Crea bases vacías migradas hasta la revisión pedida y las elimina al terminar."""
    administrador = sa.create_engine(url_bd_pruebas, isolation_level="AUTOCOMMIT")
    creadas: list[tuple[str, sa.Engine]] = []

    def _crear(revision: str) -> tuple[str, sa.Engine]:
        nombre = f"pruebacneb{uuid.uuid4().hex[:10]}"
        with administrador.connect() as conexion:
            conexion.execute(sa.text(f'CREATE DATABASE "{nombre}"'))
        url = sa.make_url(url_bd_pruebas).set(database=nombre).render_as_string(hide_password=False)
        command.upgrade(configuracion_alembic(url), revision)
        motor = sa.create_engine(url)
        creadas.append((nombre, motor))
        return url, motor

    yield _crear

    for nombre, motor in creadas:
        motor.dispose()
        with administrador.connect() as conexion:
            conexion.execute(sa.text(f'DROP DATABASE IF EXISTS "{nombre}" WITH (FORCE)'))
    administrador.dispose()


def _escalar(motor: sa.Engine, consulta: str, **parametros: object) -> object:
    with motor.connect() as conexion:
        return conexion.execute(sa.text(consulta), parametros).scalar_one()


def _insertar(conexion: sa.Connection, consulta: str, **parametros: object) -> uuid.UUID:
    return conexion.execute(sa.text(consulta + " RETURNING id"), parametros).scalar_one()


def _total_capacidades() -> int:
    competencias = [c for area in AREAS_CNEB for c in area.competencias] + list(COMPETENCIAS_TRANSVERSALES)
    return sum(len(c.capacidades) for c in competencias)


def test_base_limpia_recibe_el_catalogo_oficial_completo(base_nueva: FabricaBd) -> None:
    _, motor = base_nueva("head")

    assert _escalar(motor, "SELECT count(*) FROM asignatura") == len(AREAS_CNEB)
    assert _escalar(motor, "SELECT count(*) FROM asignatura WHERE NOT activa") == 0
    assert _escalar(motor, "SELECT count(*) FROM competencia") == (
        sum(len(area.competencias) for area in AREAS_CNEB) + len(COMPETENCIAS_TRANSVERSALES)
    )
    assert _escalar(motor, "SELECT count(*) FROM capacidad") == _total_capacidades()

    with motor.connect() as conexion:
        for area in AREAS_CNEB:
            filas = conexion.execute(
                sa.text(
                    'SELECT c.codigo FROM competencia c JOIN asignatura a ON a.id = c."asignaturaId" '
                    "WHERE a.nombre = :nombre AND a.nivel = :nivel ORDER BY c.orden"
                ),
                {"nombre": area.nombre, "nivel": area.nivel},
            )
            assert [fila[0] for fila in filas] == [c.codigo for c in area.competencias], area.nombre

        transversales = conexion.execute(
            sa.text('SELECT codigo, "asignaturaId" FROM competencia WHERE "esTransversal" ORDER BY orden')
        ).all()
        assert [(codigo, asignatura) for codigo, asignatura in transversales] == [("C28", None), ("C29", None)]

        capacidades_c23 = conexion.execute(
            sa.text(
                'SELECT k.nombre FROM capacidad k JOIN competencia c ON c.id = k."competenciaId" '
                'JOIN asignatura a ON a.id = c."asignaturaId" '
                "WHERE a.nombre = 'Matemática' AND a.nivel = 'primaria' AND c.codigo = 'C23' ORDER BY k.orden"
            )
        ).all()
        assert [fila[0] for fila in capacidades_c23] == list(AREAS_CNEB[0].competencias[0].capacidades)


def test_la_carga_adopta_el_subconjunto_de_la_semilla_sin_duplicar(base_nueva: FabricaBd) -> None:
    url, motor = base_nueva("0003")
    with motor.begin() as conexion:
        matematica = _insertar(conexion, "INSERT INTO asignatura (nombre, nivel) VALUES ('Matemática', 'secundaria')")
        cantidad = _insertar(
            conexion,
            'INSERT INTO competencia ("asignaturaId", codigo, nombre, "esTransversal", orden) '
            "VALUES (:a, 'M1', 'Resuelve problemas de cantidad', false, 1)",
            a=matematica,
        )
        traduce = _insertar(
            conexion,
            'INSERT INTO capacidad ("competenciaId", nombre, orden) '
            "VALUES (:c, 'Traduce cantidades a expresiones numéricas', 1)",
            c=cantidad,
        )
        tic = _insertar(
            conexion,
            'INSERT INTO competencia ("asignaturaId", codigo, nombre, "esTransversal", orden) '
            "VALUES (NULL, 'CT1', 'Se desenvuelve en entornos virtuales generados por las TIC', true, 1)",
        )

    command.upgrade(configuracion_alembic(url), "head")

    assert _escalar(motor, "SELECT count(*) FROM asignatura") == len(AREAS_CNEB)
    assert (
        _escalar(motor, "SELECT id FROM asignatura WHERE nombre = 'Matemática' AND nivel = 'secundaria'") == matematica
    )
    assert _escalar(motor, 'SELECT count(*) FROM competencia WHERE "asignaturaId" = :a', a=matematica) == 4
    assert _escalar(motor, "SELECT codigo FROM competencia WHERE id = :id", id=cantidad) == "C23"
    assert _escalar(motor, "SELECT codigo FROM competencia WHERE id = :id", id=tic) == "C28"
    assert _escalar(motor, 'SELECT count(*) FROM competencia WHERE "esTransversal"') == 2
    assert (
        _escalar(
            motor,
            'SELECT id FROM capacidad WHERE "competenciaId" = :c '
            "AND nombre = 'Traduce cantidades a expresiones numéricas'",
            c=cantidad,
        )
        == traduce
    )
    assert _escalar(motor, 'SELECT count(*) FROM capacidad WHERE "competenciaId" = :c', c=cantidad) == 4


def test_volver_a_aplicar_la_carga_no_duplica(base_nueva: FabricaBd) -> None:
    url, motor = base_nueva("head")
    command.downgrade(configuracion_alembic(url), "0003")
    command.upgrade(configuracion_alembic(url), "head")
    assert _escalar(motor, "SELECT count(*) FROM asignatura") == len(AREAS_CNEB)
    assert _escalar(motor, "SELECT count(*) FROM capacidad") == _total_capacidades()


def test_las_claves_unicas_rechazan_duplicados_del_catalogo(base_nueva: FabricaBd) -> None:
    _, motor = base_nueva("head")
    area = _escalar(motor, "SELECT id FROM asignatura WHERE nombre = 'Matemática' AND nivel = 'secundaria'")
    competencia = _escalar(motor, "SELECT id FROM competencia WHERE \"asignaturaId\" = :a AND codigo = 'C23'", a=area)

    duplicados = (
        (
            'INSERT INTO competencia ("asignaturaId", codigo, nombre, "esTransversal") '
            "VALUES (:a, 'C23', 'Otra competencia', false)",
            {"a": area},
        ),
        (
            'INSERT INTO competencia ("asignaturaId", codigo, nombre, "esTransversal") '
            "VALUES (NULL, 'C28', 'Otra transversal', true)",
            {},
        ),
        (
            'INSERT INTO capacidad ("competenciaId", nombre) '
            "VALUES (:c, 'Traduce cantidades a expresiones numéricas')",
            {"c": competencia},
        ),
    )
    for consulta, parametros in duplicados:
        with pytest.raises(IntegrityError), motor.begin() as conexion:
            conexion.execute(sa.text(consulta), parametros)


def test_un_solo_anio_lectivo_vigente(base_nueva: FabricaBd) -> None:
    _, motor = base_nueva("head")
    insertar = (
        'INSERT INTO "anioLectivo" (anio, "fechaInicio", "fechaFin", vigente) VALUES (:anio, :inicio, :fin, true)'
    )
    with motor.begin() as conexion:
        conexion.execute(sa.text(insertar), {"anio": 2026, "inicio": date(2026, 3, 2), "fin": date(2026, 12, 18)})
    with pytest.raises(IntegrityError), motor.begin() as conexion:
        conexion.execute(sa.text(insertar), {"anio": 2027, "inicio": date(2027, 3, 1), "fin": date(2027, 12, 17)})


def test_downgrade_conserva_lo_referenciado(base_nueva: FabricaBd) -> None:
    from app.modules.evaluacion.models import Actividad
    from app.modules.institucion.models import AnioLectivo, Seccion, Trimestre
    from tests.fabricas import crear_cuenta

    url, motor = base_nueva("head")
    area = _escalar(motor, "SELECT id FROM asignatura WHERE nombre = 'Matemática' AND nivel = 'secundaria'")
    competencia = _escalar(motor, "SELECT id FROM competencia WHERE \"asignaturaId\" = :a AND codigo = 'C23'", a=area)

    with Session(motor) as sesion:
        docente = crear_cuenta(sesion, rol="docente", documento="41257836")
        anio = AnioLectivo(anio=2026, fechaInicio=date(2026, 3, 2), fechaFin=date(2026, 12, 18), vigente=True)
        sesion.add(anio)
        sesion.flush()
        trimestre = Trimestre(
            anioLectivoId=anio.id,
            numero=1,
            nombre="I Trimestre",
            fechaInicio=date(2026, 3, 2),
            fechaFin=date(2026, 5, 29),
        )
        seccion = Seccion(anioLectivoId=anio.id, nivel="secundaria", grado=1, letra="A")
        sesion.add_all([trimestre, seccion])
        sesion.flush()
        sesion.add(
            Actividad(
                seccionId=seccion.id,
                asignaturaId=area,
                trimestreId=trimestre.id,
                docenteId=docente.personal.id,
                competenciaId=competencia,
                tipo="trabajo",
                titulo="Problemas de cantidad",
                fechaActividad=date(2026, 4, 1),
            )
        )
        sesion.commit()

    command.downgrade(configuracion_alembic(url), "0003")

    assert _escalar(motor, "SELECT count(*) FROM competencia WHERE id = :id", id=competencia) == 1
    assert _escalar(motor, "SELECT count(*) FROM asignatura WHERE id = :id", id=area) == 1
    assert _escalar(motor, "SELECT count(*) FROM asignatura WHERE nombre = 'Inglés como lengua extranjera'") == 0
    assert _escalar(motor, 'SELECT count(*) FROM competencia WHERE "esTransversal"') == 0
    assert _escalar(motor, "SELECT count(*) FROM asignatura") == 1
