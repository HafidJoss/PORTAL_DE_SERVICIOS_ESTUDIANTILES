# Spec: base-de-datos · Requirement: Carga idempotente de datos de referencia oficiales del CNEB (RF03, ADR-001, ADR-010)  # noqa: E501
"""Pruebas unitarias de coherencia del archivo de datos oficiales del CNEB 2016."""

import re

from migrations.datos.cneb_2016 import AREAS_CNEB, COMPETENCIAS_TRANSVERSALES

PATRON_CODIGO = re.compile(r"^C([1-9]|[12][0-9]|3[01])$")
NIVELES_VALIDOS = {"primaria", "secundaria"}


def _todas_las_competencias():
    for area in AREAS_CNEB:
        yield from area.competencias
    yield from COMPETENCIAS_TRANSVERSALES


class TestEstructuraDatosCneb:
    def test_las_estructuras_son_inmutables(self) -> None:
        assert isinstance(AREAS_CNEB, tuple)
        assert isinstance(COMPETENCIAS_TRANSVERSALES, tuple)
        for area in AREAS_CNEB:
            assert isinstance(area.competencias, tuple)
            for competencia in area.competencias:
                assert isinstance(competencia.capacidades, tuple)

    def test_no_hay_areas_duplicadas_por_nivel(self) -> None:
        claves = [(area.nivel, area.nombre) for area in AREAS_CNEB]
        assert len(claves) == len(set(claves))

    def test_las_areas_tienen_nivel_valido_y_competencias(self) -> None:
        for area in AREAS_CNEB:
            assert area.nivel in NIVELES_VALIDOS
            assert area.competencias, f"El área {area.nombre} ({area.nivel}) no tiene competencias."

    def test_ambos_niveles_tienen_areas(self) -> None:
        assert {area.nivel for area in AREAS_CNEB} == NIVELES_VALIDOS

    def test_no_hay_codigos_duplicados_por_area(self) -> None:
        for area in AREAS_CNEB:
            codigos = [competencia.codigo for competencia in area.competencias]
            assert len(codigos) == len(set(codigos)), f"Códigos repetidos en {area.nombre} ({area.nivel})."

    def test_no_hay_capacidades_duplicadas_por_competencia(self) -> None:
        for competencia in _todas_las_competencias():
            assert competencia.capacidades, f"La competencia {competencia.codigo} no tiene capacidades."
            assert len(competencia.capacidades) == len(set(competencia.capacidades))

    def test_los_codigos_usan_el_numero_oficial(self) -> None:
        for competencia in _todas_las_competencias():
            assert PATRON_CODIGO.match(competencia.codigo), competencia.codigo

    def test_un_codigo_tiene_el_mismo_nombre_en_todas_las_areas(self) -> None:
        nombres: dict[str, str] = {}
        for competencia in _todas_las_competencias():
            previo = nombres.setdefault(competencia.codigo, competencia.nombre)
            assert previo == competencia.nombre, competencia.codigo

    def test_las_longitudes_caben_en_el_esquema(self) -> None:
        for area in AREAS_CNEB:
            assert len(area.nombre) <= 80
        for competencia in _todas_las_competencias():
            assert len(competencia.codigo) <= 10
            assert len(competencia.nombre) <= 255
            assert all(len(capacidad) <= 255 for capacidad in competencia.capacidades)


class TestCompetenciasTransversales:
    def test_son_c28_y_c29(self) -> None:
        assert [competencia.codigo for competencia in COMPETENCIAS_TRANSVERSALES] == ["C28", "C29"]

    def test_ninguna_competencia_de_area_es_transversal(self) -> None:
        codigos_transversales = {competencia.codigo for competencia in COMPETENCIAS_TRANSVERSALES}
        for area in AREAS_CNEB:
            for competencia in area.competencias:
                assert competencia.codigo not in codigos_transversales


class TestCompatibilidadConLaSemilla:
    def test_existen_las_areas_que_usa_la_semilla(self) -> None:
        claves = {(area.nivel, area.nombre) for area in AREAS_CNEB}
        assert ("secundaria", "Matemática") in claves
        assert ("secundaria", "Comunicación") in claves
        assert ("primaria", "Personal Social") in claves
