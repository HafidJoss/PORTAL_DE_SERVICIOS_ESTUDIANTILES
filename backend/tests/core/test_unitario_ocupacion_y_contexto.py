# Spec: institucion · Requirement: Persistencia relacional del catálogo escolar, trimestres y solicitudes operativas (RF03, RF04, RF05, RF18, ADR-008)  # noqa: E501
"""Pruebas unitarias para los protocolos transversales `core.ocupacion` y `core.directorio`."""

import uuid

import pytest

from app.core.directorio import PersonalActivo, ResumenCuentasDirectorio
from app.core.ocupacion import (
    ContextoEstudiante,
    obtener_contexto_escolar,
    obtener_ocupacion,
    registrar_contexto_escolar,
    registrar_ocupacion,
)


def test_fallback_seguro_cuando_no_hay_ocupacion_ni_contexto_registrados():
    registrar_ocupacion(None)
    registrar_contexto_escolar(None)
    seccion_id = uuid.uuid4()
    estudiante_id = uuid.uuid4()
    personal_id = uuid.uuid4()

    ocupacion = obtener_ocupacion()
    contexto = obtener_contexto_escolar()

    assert ocupacion.contar_en_seccion(None, seccion_id) == 0  # type: ignore[arg-type]
    assert ocupacion.contar_por_secciones(None, [seccion_id]) == {}  # type: ignore[arg-type]
    assert contexto.contexto_estudiantes(None, [estudiante_id]) == {}  # type: ignore[arg-type]
    assert contexto.secciones_de_docente(None, personal_id) == []  # type: ignore[arg-type]


def test_registro_y_consulta_de_ocupacion_y_contexto_personalizados():
    sec_id = uuid.uuid4()
    est_id = uuid.uuid4()
    doc_id = uuid.uuid4()

    class _OcupacionFalsa:
        def contar_en_seccion(self, sesion, seccion_id):
            return 28 if seccion_id == sec_id else 0

        def contar_por_secciones(self, sesion, seccion_ids):
            return {sid: (28 if sid == sec_id else 0) for sid in seccion_ids}

    class _ContextoFalso:
        def contexto_estudiantes(self, sesion, estudiante_ids):
            return {est_id: ContextoEstudiante(grado_seccion="3.° B", tutor="Prof. Julio Gamboa")}

        def secciones_de_docente(self, sesion, personal_id):
            return ["3.° A", "3.° B"] if personal_id == doc_id else []

    try:
        registrar_ocupacion(_OcupacionFalsa())
        registrar_contexto_escolar(_ContextoFalso())

        assert obtener_ocupacion().contar_en_seccion(None, sec_id) == 28  # type: ignore[arg-type]
        assert obtener_ocupacion().contar_por_secciones(None, [sec_id])[sec_id] == 28  # type: ignore[arg-type]
        ctx = obtener_contexto_escolar().contexto_estudiantes(None, [est_id])  # type: ignore[arg-type]
        assert ctx[est_id].grado_seccion == "3.° B"
        assert ctx[est_id].tutor == "Prof. Julio Gamboa"
        assert obtener_contexto_escolar().secciones_de_docente(None, doc_id) == ["3.° A", "3.° B"]  # type: ignore[arg-type]
    finally:
        registrar_ocupacion(None)
        registrar_contexto_escolar(None)


def test_dataclasses_ampliados_de_directorio_son_inmutables():
    personal = PersonalActivo(
        personal_id=uuid.uuid4(),
        persona_id=uuid.uuid4(),
        nombre_completo="Julio Gamboa Rojas",
        cargo="docente",
    )
    resumen = ResumenCuentasDirectorio(activas=5, pendientes=2, bloqueadas=1)

    assert personal.cargo == "docente"
    assert (resumen.activas, resumen.pendientes, resumen.bloqueadas) == (5, 2, 1)
    with pytest.raises(AttributeError):
        personal.cargo = "auxiliar"  # type: ignore[misc]
