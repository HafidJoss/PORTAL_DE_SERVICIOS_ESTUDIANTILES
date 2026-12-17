# Spec: matriculas · Requirement: Persistencia de nómina vigente y permisos de Secretaría Académica (RF21, RF18, AC04)
"""Pruebas de integración de RepositorioMatriculasBD contra PostgreSQL 16 real."""

import uuid
from datetime import date

import pytest
from sqlalchemy.orm import Session

from app.modules.institucion.models import AnioLectivo, Seccion
from app.modules.matriculas.exceptions import MatriculaDuplicadaError
from app.modules.matriculas.models import Matricula
from app.modules.matriculas.repository import RepositorioMatriculasBD
from tests.fabricas import crear_cuenta

pytestmark = pytest.mark.integracion


@pytest.fixture
def repositorio(sesion_bd: Session) -> RepositorioMatriculasBD:
    return RepositorioMatriculasBD(sesion_bd)


def _crear_escenario_bd(sesion_bd: Session):
    anio_2026 = AnioLectivo(
        anio=2026,
        fechaInicio=date(2026, 3, 2),
        fechaFin=date(2026, 12, 18),
        vigente=True,
    )
    anio_2025 = AnioLectivo(
        anio=2025,
        fechaInicio=date(2025, 3, 3),
        fechaFin=date(2025, 12, 19),
        vigente=False,
    )
    sesion_bd.add_all([anio_2026, anio_2025])
    sesion_bd.flush()

    sec_3a = Seccion(anioLectivoId=anio_2026.id, nivel="secundaria", grado=3, letra="A")
    sec_3b = Seccion(anioLectivoId=anio_2026.id, nivel="secundaria", grado=3, letra="B")
    sec_1a = Seccion(anioLectivoId=anio_2026.id, nivel="secundaria", grado=1, letra="A")
    sesion_bd.add_all([sec_3a, sec_3b, sec_1a])
    sesion_bd.flush()

    c_pool_1 = crear_cuenta(sesion_bd, rol="estudiante", documento="74500111", nombres="Thiago", apellidos="Prado")
    c_pool_2 = crear_cuenta(sesion_bd, rol="estudiante", documento="74500112", nombres="Josué", apellidos="Torres")
    c_sec_act = crear_cuenta(sesion_bd, rol="estudiante", documento="72458193", nombres="Luis", apellidos="Quispe")
    c_sec_ret = crear_cuenta(sesion_bd, rol="estudiante", documento="73011254", nombres="Camila", apellidos="Alarcón")
    c_sec_3a = crear_cuenta(sesion_bd, rol="estudiante", documento="73011255", nombres="Diego", apellidos="Mendoza")

    assert c_pool_1.estudiante is not None
    assert c_pool_2.estudiante is not None
    assert c_sec_act.estudiante is not None
    assert c_sec_ret.estudiante is not None
    assert c_sec_3a.estudiante is not None

    m_pool_1 = Matricula(
        estudianteId=c_pool_1.estudiante.id,
        anioLectivoId=anio_2026.id,
        seccionId=None,
        nivel="secundaria",
        grado=1,
        observacion="Va a 1.° de Secundaria · Traslado",
    )
    m_pool_2 = Matricula(
        estudianteId=c_pool_2.estudiante.id,
        anioLectivoId=anio_2026.id,
        seccionId=None,
        nivel="secundaria",
        grado=4,
    )
    m_pool_2025 = Matricula(
        estudianteId=c_pool_1.estudiante.id,
        anioLectivoId=anio_2025.id,
        seccionId=None,
        nivel="primaria",
        grado=6,
    )
    m_3b_act = Matricula(
        estudianteId=c_sec_act.estudiante.id,
        anioLectivoId=anio_2026.id,
        seccionId=sec_3b.id,
        nivel="secundaria",
        grado=3,
        estado="activo",
    )
    m_3b_ret = Matricula(
        estudianteId=c_sec_ret.estudiante.id,
        anioLectivoId=anio_2026.id,
        seccionId=sec_3b.id,
        nivel="secundaria",
        grado=3,
        estado="retirado",
    )
    m_3a_act = Matricula(
        estudianteId=c_sec_3a.estudiante.id,
        anioLectivoId=anio_2026.id,
        seccionId=sec_3a.id,
        nivel="secundaria",
        grado=3,
        estado="activo",
    )
    sesion_bd.add_all([m_pool_1, m_pool_2, m_pool_2025, m_3b_act, m_3b_ret, m_3a_act])
    sesion_bd.flush()

    return {
        "anio_2026": anio_2026,
        "anio_2025": anio_2025,
        "sec_3a": sec_3a,
        "sec_3b": sec_3b,
        "sec_1a": sec_1a,
        "m_pool_1": m_pool_1,
        "m_pool_2": m_pool_2,
        "m_3b_act": m_3b_act,
        "m_3b_ret": m_3b_ret,
        "m_3a_act": m_3a_act,
        "est_pool_1": c_pool_1.estudiante.id,
        "est_3b_act": c_sec_act.estudiante.id,
        "est_3b_ret": c_sec_ret.estudiante.id,
    }


def test_listar_pool_y_listar_por_seccion_explotan_indices(
    repositorio: RepositorioMatriculasBD, sesion_bd: Session
) -> None:
    esc = _crear_escenario_bd(sesion_bd)

    pool = repositorio.listar_pool(esc["anio_2026"].id)
    assert [m.id for m in pool] == [esc["m_pool_1"].id, esc["m_pool_2"].id]

    nomina_3b = repositorio.listar_por_seccion(esc["sec_3b"].id)
    assert {m.id for m in nomina_3b} == {esc["m_3b_act"].id, esc["m_3b_ret"].id}


def test_obtener_por_estudiante_activas_y_conteos_agrupados(
    repositorio: RepositorioMatriculasBD, sesion_bd: Session
) -> None:
    esc = _crear_escenario_bd(sesion_bd)

    encontrada = repositorio.obtener_por_estudiante_y_anio(esc["est_3b_act"], esc["anio_2026"].id)
    assert encontrada is not None
    assert encontrada.id == esc["m_3b_act"].id
    assert repositorio.obtener_por_estudiante_y_anio(uuid.uuid4(), esc["anio_2026"].id) is None

    activas = repositorio.obtener_activas_por_estudiantes(
        [esc["est_3b_act"], esc["est_3b_ret"]], esc["anio_2026"].id
    )
    assert [m.id for m in activas] == [esc["m_3b_act"].id]
    assert repositorio.obtener_activas_por_estudiantes([], esc["anio_2026"].id) == []

    assert repositorio.contar_en_seccion(esc["sec_3b"].id) == 2
    assert repositorio.contar_en_seccion(esc["sec_1a"].id) == 0
    assert repositorio.contar_por_secciones(
        [esc["sec_3a"].id, esc["sec_3b"].id, esc["sec_1a"].id]
    ) == {
        esc["sec_3a"].id: 1,
        esc["sec_3b"].id: 2,
        esc["sec_1a"].id: 0,
    }
    assert repositorio.contar_por_secciones([]) == {}


def test_guardar_persiste_cambios_con_flush_sin_commit(
    repositorio: RepositorioMatriculasBD, sesion_bd: Session
) -> None:
    esc = _crear_escenario_bd(sesion_bd)
    matricula = esc["m_pool_1"]
    matricula.seccionId = esc["sec_1a"].id
    matricula.estado = "trasladado"
    matricula.observacion = "Asignado en prueba"

    repositorio.guardar(matricula)

    assert repositorio.listar_pool(esc["anio_2026"].id) == [esc["m_pool_2"]]
    assert repositorio.contar_en_seccion(esc["sec_1a"].id) == 1


def test_crear_matricula_aparece_en_pool_y_rechaza_duplicada_por_anio(
    repositorio: RepositorioMatriculasBD, sesion_bd: Session
) -> None:
    esc = _crear_escenario_bd(sesion_bd)
    nuevo = crear_cuenta(sesion_bd, rol="estudiante", documento="75112233", nombres="Ana", apellidos="Alumna Uno")

    creada = repositorio.crear_matricula(
        estudiante_id=nuevo.estudiante.id,
        anio_lectivo_id=esc["anio_2026"].id,
        nivel="secundaria",
        grado=1,
        observacion="Va a 1.° de Secundaria",
    )

    pool_ids = {m.id for m in repositorio.listar_pool(esc["anio_2026"].id)}
    assert creada.id in pool_ids
    assert nuevo.estudiante.id in repositorio.estudiantes_matriculados_en_anio(
        [nuevo.estudiante.id, uuid.uuid4()], esc["anio_2026"].id
    )

    # Duplicado en el mismo año rechazado por clave única (estudianteId, anioLectivoId) -> 409
    with pytest.raises(MatriculaDuplicadaError):
        repositorio.crear_matricula(
            estudiante_id=nuevo.estudiante.id,
            anio_lectivo_id=esc["anio_2026"].id,
            nivel="secundaria",
            grado=1,
        )
