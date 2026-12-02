# Spec: reportes · Requirement: Generación asíncrona e idempotente de libretas PDF en Cloud Storage privado (RF15, RF27, RF28, RF30, ADR-002, ADR-003, ADR-009)  # noqa: E501
# Spec: reportes · Requirement: Exportación de calificaciones SIAGIE y actas según alcance del rol (RF16, RC06, AC04, RF29)  # noqa: E501
"""Pruebas unitarias de ServicioReportes con repositorios, storage y servicios falsos (sin BD)."""

import logging
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime

import pytest

from app.core.storage import AlmacenamientoLocal
from app.modules.identidad.service import UsuarioAutenticado
from app.modules.institucion.service import InfoAsignaturaCneb, InfoCompetenciaCneb, InfoSeccion, InfoTrimestre
from app.modules.matriculas.service import EstudianteActivoSeccion
from app.modules.reportes.exceptions import (
    AlcanceExportacionDenegadoError,
    CierreIncompletoExportacionError,
    DocumentoNoDisponibleError,
    LibretaNoPublicadaError,
)
from app.modules.reportes.schemas import SolicitudDescargaSiagieIn
from app.modules.reportes.service import ServicioReportes


@dataclass
class _LibretaFalsa:
    estudianteId: uuid.UUID
    trimestreId: uuid.UUID
    seccionId: uuid.UUID
    estado: str
    rutaStorageUuid: uuid.UUID | None
    claveIdempotencia: str
    generadaEn: datetime | None = None
    publicadaEn: datetime | None = None
    id: uuid.UUID = field(default_factory=uuid.uuid4)


@dataclass
class _ExportacionFalsa:
    seccionId: uuid.UUID
    trimestreId: uuid.UUID
    solicitadoPorId: uuid.UUID
    formato: str
    estado: str
    rutaStorageUuid: uuid.UUID | None
    claveIdempotencia: str
    generadoEn: datetime | None = None
    id: uuid.UUID = field(default_factory=uuid.uuid4)


class RepoReportesFalso:
    def __init__(self) -> None:
        self.libretas: dict[tuple[uuid.UUID, uuid.UUID], _LibretaFalsa] = {}
        self.exportaciones: dict[str, _ExportacionFalsa] = {}

    def obtener_libreta(self, estudiante_id: uuid.UUID, trimestre_id: uuid.UUID):
        return self.libretas.get((estudiante_id, trimestre_id))

    def listar_libretas_estudiante(self, estudiante_id: uuid.UUID):
        return [libreta for libreta in self.libretas.values() if libreta.estudianteId == estudiante_id]

    def guardar_libreta(
        self,
        *,
        estudiante_id: uuid.UUID,
        trimestre_id: uuid.UUID,
        seccion_id: uuid.UUID,
        estado: str,
        ruta_storage_uuid: uuid.UUID,
        clave_idempotencia: str,
        generada_en: datetime,
        publicada_en: datetime | None = None,
    ) -> _LibretaFalsa:
        clave = (estudiante_id, trimestre_id)
        existente = self.libretas.get(clave)
        if existente is None:
            lib = _LibretaFalsa(
                estudianteId=estudiante_id,
                trimestreId=trimestre_id,
                seccionId=seccion_id,
                estado=estado,
                rutaStorageUuid=ruta_storage_uuid,
                claveIdempotencia=clave_idempotencia,
                generadaEn=generada_en,
                publicadaEn=publicada_en,
            )
            self.libretas[clave] = lib
            return lib
        existente.estado = estado
        existente.rutaStorageUuid = ruta_storage_uuid
        existente.claveIdempotencia = clave_idempotencia
        existente.generadaEn = generada_en
        existente.publicadaEn = publicada_en
        return existente

    def obtener_exportacion_por_clave(self, clave_idempotencia: str):
        return self.exportaciones.get(clave_idempotencia)

    def guardar_exportacion(
        self,
        *,
        seccion_id: uuid.UUID,
        trimestre_id: uuid.UUID,
        solicitado_por_id: uuid.UUID,
        formato: str,
        estado: str,
        ruta_storage_uuid: uuid.UUID,
        clave_idempotencia: str,
        generado_en: datetime,
    ) -> _ExportacionFalsa:
        exp = _ExportacionFalsa(
            seccionId=seccion_id,
            trimestreId=trimestre_id,
            solicitadoPorId=solicitado_por_id,
            formato=formato,
            estado=estado,
            rutaStorageUuid=ruta_storage_uuid,
            claveIdempotencia=clave_idempotencia,
            generadoEn=generado_en,
        )
        self.exportaciones[clave_idempotencia] = exp
        return exp


class InstitucionReportesFalsa:
    def __init__(self, *, t1_publicada: bool = True, t3_publicada: bool = False) -> None:
        self.anio_id = uuid.uuid4()
        self.sec_id = uuid.uuid4()
        self.otra_sec_id = uuid.uuid4()
        self.asig_id = uuid.uuid4()
        self.comp1_id = uuid.uuid4()
        self.t1 = InfoTrimestre(uuid.uuid4(), self.anio_id, 1, "I Trimestre", "cerrado", t1_publicada, 1)
        self.t2 = InfoTrimestre(uuid.uuid4(), self.anio_id, 2, "II Trimestre", "cerrado", True, 1)
        self.t3 = InfoTrimestre(uuid.uuid4(), self.anio_id, 3, "III Trimestre", "enEvaluacion", t3_publicada, 1)
        self.sec = InfoSeccion(self.sec_id, self.anio_id, "Secundaria", 3, "B", "3.° B", uuid.uuid4(), "Julio Gamboa")
        self.otra_sec = InfoSeccion(
            self.otra_sec_id, self.anio_id, "Secundaria", 1, "A", "1.° A", uuid.uuid4(), "Otro Docente"
        )
        self.asig = InfoAsignaturaCneb(
            id=self.asig_id,
            nombre="Matemática",
            nivel="Secundaria",
            competencias=(
                InfoCompetenciaCneb(
                    id=self.comp1_id,
                    asignatura_id=self.asig_id,
                    codigo="M1",
                    nombre="Resuelve problemas de cantidad",
                    es_transversal=False,
                    capacidades=(),
                ),
            ),
        )

    def obtener_anio_vigente(self):
        return type("Anio", (), {"id": self.anio_id, "anio": 2026})()

    def listar_trimestres_vigentes_info(self):
        return [self.t1, self.t2, self.t3]

    def obtener_trimestre_por_numero_o_id(self, identificador):
        for t in (self.t1, self.t2, self.t3):
            if str(t.numero) == str(identificador) or str(t.id) == str(identificador):
                return t
        from app.modules.institucion.exceptions import RecursoInstitucionNoEncontradoError

        raise RecursoInstitucionNoEncontradoError(f"Trimestre '{identificador}' no encontrado.")

    def obtener_info_seccion(self, seccion_id: uuid.UUID):
        if seccion_id == self.sec_id:
            return self.sec
        if seccion_id == self.otra_sec_id:
            return self.otra_sec
        from app.modules.institucion.exceptions import RecursoInstitucionNoEncontradoError

        raise RecursoInstitucionNoEncontradoError("Sección no encontrada.")

    def listar_secciones_vigentes_info(self):
        return [self.sec, self.otra_sec]

    def listar_secciones_de_docente_info(self, personal_id: uuid.UUID):
        return [self.sec]

    def docente_asignado_a_seccion(self, personal_id: uuid.UUID, seccion_id: uuid.UUID) -> bool:
        return seccion_id == self.sec_id

    def listar_catalogo_cneb_nivel(self, nivel_etiqueta: str):
        return [self.asig]

    def obtener_asignatura_docente_en_seccion(self, personal_id: uuid.UUID, seccion_id: uuid.UUID):
        return self.asig


class EvaluacionReportesFalsa:
    def __init__(self, niveles_por_sec_trim: dict[tuple[uuid.UUID, uuid.UUID], list[dict]]) -> None:
        self._niveles = niveles_por_sec_trim

    def listar_niveles_confirmados_seccion(self, seccion_id: uuid.UUID, trimestre_id: uuid.UUID):
        return list(self._niveles.get((seccion_id, trimestre_id), []))

    def obtener_situacion_final_estudiante(self, estudiante_id: uuid.UUID, anio_lectivo_id: uuid.UUID):
        return "PRO"


class MatriculasReportesFalsa:
    def __init__(self, mapa: dict[uuid.UUID, list[EstudianteActivoSeccion]]) -> None:
        self._mapa = mapa

    def listar_estudiantes_activos_seccion(self, seccion_id: uuid.UUID):
        return list(self._mapa.get(seccion_id, []))


def _actor(rol: str = "estudiante") -> UsuarioAutenticado:
    return UsuarioAutenticado(
        id=uuid.uuid4(),
        rol=rol,
        documento="72458193",
        version_sesion=0,
        inicio_sesion=datetime(2026, 11, 15, 8, 0, tzinfo=UTC),
        csrf="csrf",
    )


def _armar(tmp_path):
    repo = RepoReportesFalso()
    inst = InstitucionReportesFalsa()
    est1 = EstudianteActivoSeccion(uuid.uuid4(), "Luis Ángel Quispe Huamán", "72458193", "05123487210042")
    niveles = {
        (inst.sec_id, inst.t1.id): [
            {
                "estudiante_id": est1.estudiante_id,
                "competencia_id": inst.comp1_id,
                "nivel": "A",
                "conclusion": "Logro esperado.",
                "confirmado": True,
            }
        ],
        (inst.sec_id, inst.t2.id): [
            {
                "estudiante_id": est1.estudiante_id,
                "competencia_id": inst.comp1_id,
                "nivel": "AD",
                "conclusion": "Destacado.",
                "confirmado": True,
            }
        ],
        # T3 sin confirmar para probar rechazo 409
        (inst.sec_id, inst.t3.id): [],
    }
    storage = AlmacenamientoLocal(directorio_base=tmp_path, secreto_firma="secreto-reportes-test")
    servicio = ServicioReportes(
        repo,
        institucion=inst,
        matriculas=MatriculasReportesFalsa({inst.sec_id: [est1], inst.otra_sec_id: [est1]}),
        evaluacion=EvaluacionReportesFalsa(niveles),
        storage=storage,
        reloj=lambda: datetime(2026, 11, 15, 12, 0, tzinfo=UTC),
    )
    return servicio, repo, inst, storage, est1


def test_lote_libretas_idempotente_y_reemision_tras_reapertura(tmp_path):
    servicio, repo, inst, _, est1 = _armar(tmp_path)

    r1 = servicio.procesar_lote_libretas_seccion(
        trimestre_id=inst.t1.id, seccion_id=inst.sec_id, clave_lote=f"libreta:{inst.t1.id}:{inst.sec_id}:v1"
    )
    assert (r1.generadas, r1.reutilizadas) == (1, 0)
    ruta_v1 = repo.obtener_libreta(est1.estudiante_id, inst.t1.id).rutaStorageUuid

    # Mismo trimestre sin reapertura -> reutiliza
    r2 = servicio.procesar_lote_libretas_seccion(
        trimestre_id=inst.t1.id, seccion_id=inst.sec_id, clave_lote=f"libreta:{inst.t1.id}:{inst.sec_id}:v1"
    )
    assert (r2.generadas, r2.reutilizadas) == (0, 1)
    assert repo.obtener_libreta(est1.estudiante_id, inst.t1.id).rutaStorageUuid == ruta_v1

    # Tras reapertura (version incrementada) -> reemite sin duplicar fila
    inst.t1 = InfoTrimestre(inst.t1.id, inst.anio_id, 1, "I Trimestre", "cerrado", True, 2)
    r3 = servicio.procesar_lote_libretas_seccion(
        trimestre_id=inst.t1.id, seccion_id=inst.sec_id, clave_lote=f"libreta:{inst.t1.id}:{inst.sec_id}:v2"
    )
    assert (r3.generadas, r3.reutilizadas) == (1, 0)
    assert repo.obtener_libreta(est1.estudiante_id, inst.t1.id).rutaStorageUuid != ruta_v1
    assert len(repo.libretas) == 1


def test_descarga_libreta_exige_publicada_409_404_y_registra_portal_accesos(tmp_path, caplog):
    servicio, _, inst, _, est1 = _armar(tmp_path)
    actor = _actor("estudiante")

    # T3 no publicada -> 409
    with pytest.raises(LibretaNoPublicadaError):
        servicio.generar_descarga_libreta(
            actor, estudiante_id=est1.estudiante_id, trimestre_numero=3, ip="181.65.22.14"
        )

    # T1 publicada pero sin archivo generado aún -> 404
    with pytest.raises(DocumentoNoDisponibleError):
        servicio.generar_descarga_libreta(
            actor, estudiante_id=est1.estudiante_id, trimestre_numero=1, ip="181.65.22.14"
        )

    servicio.procesar_lote_libretas_seccion(
        trimestre_id=inst.t1.id, seccion_id=inst.sec_id, clave_lote=f"libreta:{inst.t1.id}:{inst.sec_id}:v1"
    )
    with caplog.at_level(logging.INFO, logger="portal.accesos"):
        desc = servicio.generar_descarga_libreta(
            actor, estudiante_id=est1.estudiante_id, trimestre_numero=1, ip="181.65.22.14"
        )
    assert desc.expira_en_segundos == 900
    assert desc.nombre_archivo.endswith(".pdf")
    assert any(
        '"evento": "descargaLibreta"' in r.getMessage() and "181.65.22.14" in r.getMessage() for r in caplog.records
    )


def test_exportacion_docente_vs_institucional_alcance_y_cierre_incompleto(tmp_path, caplog):
    servicio, _, inst, _, _ = _armar(tmp_path)
    doc = _actor("docente")
    dir_actor = _actor("direccion")
    personal_id = uuid.uuid4()

    # Docente en sección ajena -> 403
    with pytest.raises(AlcanceExportacionDenegadoError):
        servicio.exportar_siagie_docente(
            doc,
            personal_id=personal_id,
            seccion_id=inst.otra_sec_id,
            datos=SolicitudDescargaSiagieIn(trimestre_id=1, formato="excel_siagie"),
            ip="181.65.22.14",
        )

    # Docente en T3 incompleto -> 409
    with pytest.raises(CierreIncompletoExportacionError):
        servicio.exportar_siagie_docente(
            doc,
            personal_id=personal_id,
            seccion_id=inst.sec_id,
            datos=SolicitudDescargaSiagieIn(trimestre_id=3, formato="excel_siagie"),
            ip="181.65.22.14",
        )

    with caplog.at_level(logging.INFO, logger="portal.accesos"):
        ok_doc = servicio.exportar_siagie_docente(
            doc,
            personal_id=personal_id,
            seccion_id=inst.sec_id,
            datos=SolicitudDescargaSiagieIn(trimestre_id=1, formato="excel_siagie"),
            ip="181.65.22.14",
        )
        ok_inst = servicio.exportar_siagie_institucional(
            dir_actor,
            seccion_id=inst.sec_id,
            datos=SolicitudDescargaSiagieIn(trimestre_id=2, formato="acta_preliminar"),
            ip="181.65.22.14",
        )
    assert ok_doc.nombre_archivo.endswith(".xlsx")
    assert ok_inst.nombre_archivo.endswith(".pdf")
    assert any('"evento": "exportacionSiagie"' in r.getMessage() for r in caplog.records)
    assert any('"evento": "exportacionActa"' in r.getMessage() for r in caplog.records)


def test_resumen_siagie_docente_devuelve_asignatura_especifica_por_seccion(tmp_path):
    servicio, _, inst, _, _ = _armar(tmp_path)
    asig_primaria_id = uuid.uuid4()
    asig_primaria = InfoAsignaturaCneb(
        id=asig_primaria_id,
        nombre="Personal Social",
        nivel="Primaria",
        competencias=(
            InfoCompetenciaCneb(
                id=uuid.uuid4(),
                asignatura_id=asig_primaria_id,
                codigo="PS1",
                nombre="Construye su identidad",
                es_transversal=False,
                capacidades=(),
            ),
        ),
    )
    inst.listar_secciones_de_docente_info = lambda _pid: [inst.otra_sec, inst.sec]
    inst.obtener_asignatura_docente_en_seccion = (
        lambda _pid, sid: asig_primaria if sid == inst.otra_sec_id else inst.asig
    )

    resumen = servicio.obtener_resumen_siagie_docente(personal_id=uuid.uuid4())
    t3 = resumen.trimestres[-1]
    por_id = {s.seccion_id: s for s in t3.secciones}

    assert por_id[str(inst.otra_sec_id)].asignatura == "Personal Social"
    assert por_id[str(inst.sec_id)].asignatura == "Matemática"
