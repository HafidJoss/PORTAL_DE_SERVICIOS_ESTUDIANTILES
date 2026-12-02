"""Capa de negocio del módulo de reportes sobre PostgreSQL 16 (RF15, RF16, RF27–RF30, ADR-002, ADR-003, ADR-008)."""

import json
import logging
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, Protocol

from app.core.excel import FilaEstudianteExcel, generar_excel_siagie
from app.core.ocupacion import ContextoEscolar, obtener_contexto_escolar
from app.core.pdf import DatosLibretaPdf, renderizar_acta_pdf, renderizar_libreta_pdf
from app.core.roles import etiqueta_rol
from app.core.storage import TTL_URL_FIRMADA_SEGUNDOS, AlmacenamientoObjetos, obtener_almacenamiento
from app.modules.identidad.service import UsuarioAutenticado

from . import reglas
from .exceptions import (
    AlcanceExportacionDenegadoError,
    DocumentoNoDisponibleError,
)
from .schemas import (
    AreaLibretaOut,
    FilaLibretaCompetenciaOut,
    LibretasOut,
    ResultadoLoteLibretasOut,
    ResumenSiagieDocenteOut,
    ResumenSiagieInstitucionalOut,
    SeccionSiagieEstadoOut,
    SituacionFinalOut,
    SolicitudDescargaSiagieIn,
    TrimestreLibretaOut,
    TrimestreSiagieOut,
    UrlDescargaOut,
)

registro_accesos = logging.getLogger("portal.accesos")

_RANGOS_DEFECTO: dict[int, str] = {
    1: "Mar – May",
    2: "Jun – Sep",
    3: "Sep – Dic",
}


class RepositorioReportes(Protocol):
    def obtener_libreta(self, estudiante_id: uuid.UUID, trimestre_id: uuid.UUID) -> Any | None: ...
    def listar_libretas_estudiante(self, estudiante_id: uuid.UUID) -> list[Any]: ...
    def guardar_libreta(self, **datos: Any) -> Any: ...
    def obtener_exportacion_por_clave(self, clave_idempotencia: str) -> Any | None: ...
    def guardar_exportacion(self, **datos: Any) -> Any: ...


class ServicioReportes:
    """Casos de uso de libretas PDF, worker de lotes, exportación SIAGIE y actas (RF15, RF16)."""

    def __init__(
        self,
        repositorio: RepositorioReportes,
        *,
        institucion: Any,
        matriculas: Any,
        evaluacion: Any,
        storage: AlmacenamientoObjetos | None = None,
        contexto_escolar: ContextoEscolar | None = None,
        sesion: Any = None,
        nombre_institucion: str = "I.E. Emblemática Mariscal Cáceres",
        reloj: Callable[[], datetime] | None = None,
    ) -> None:
        self._repo = repositorio
        self._institucion = institucion
        self._matriculas = matriculas
        self._evaluacion = evaluacion
        self._storage = storage
        self._contexto_inyectado = contexto_escolar
        self._sesion = sesion
        self._nombre_institucion = nombre_institucion
        self._reloj = reloj or (lambda: datetime.now(UTC))

    # --- Worker asíncrono idempotente por sección (ADR-003, ADR-009, RF30) ----------------------

    def procesar_lote_libretas_seccion(
        self,
        *,
        trimestre_id: uuid.UUID,
        seccion_id: uuid.UUID,
        clave_lote: str,
    ) -> ResultadoLoteLibretasOut:
        """Genera o reutiliza idempotentemente las libretas PDF de todos los estudiantes de una sección."""
        trimestre = self._institucion.obtener_trimestre_por_numero_o_id(trimestre_id)
        info_sec = self._institucion.obtener_info_seccion(seccion_id)
        estudiantes = self._matriculas.listar_estudiantes_activos_seccion(seccion_id)
        catalogo = self._institucion.listar_catalogo_cneb_nivel(info_sec.nivel)
        niveles_sec = self._evaluacion.listar_niveles_confirmados_seccion(seccion_id, trimestre.id)
        niv_por_est_comp = {(n["estudiante_id"], n["competencia_id"]): n for n in niveles_sec if n["confirmado"]}

        storage = self._storage or obtener_almacenamiento()
        ahora = self._reloj()
        generadas = 0
        reutilizadas = 0

        for est in estudiantes:
            clave = reglas.clave_idempotencia_libreta(
                trimestre_id=trimestre.id,
                estudiante_id=est.estudiante_id,
                version_trimestre=trimestre.version,
            )
            existente = self._repo.obtener_libreta(est.estudiante_id, trimestre.id)
            if (
                existente is not None
                and existente.claveIdempotencia == clave
                and existente.estado in {"generado", "publicado"}
                and existente.rutaStorageUuid is not None
            ):
                reutilizadas += 1
                continue

            areas_pdf: list[tuple[str, str, str, str]] = []
            for asig in catalogo:
                for comp in asig.competencias:
                    dato_n = niv_por_est_comp.get((est.estudiante_id, comp.id))
                    areas_pdf.append(
                        (
                            asig.nombre,
                            comp.nombre,
                            dato_n["nivel"] if dato_n and dato_n["nivel"] else "—",
                            dato_n["conclusion"] if dato_n else "",
                        )
                    )

            sf = (
                self._evaluacion.obtener_situacion_final_estudiante(est.estudiante_id, trimestre.anio_lectivo_id)
                if trimestre.numero == 3
                else None
            )
            pdf_bytes = renderizar_libreta_pdf(
                DatosLibretaPdf(
                    institucion=self._nombre_institucion,
                    estudiante_nombre=est.nombre_completo,
                    codigo_siagie=est.codigo_siagie,
                    grado_seccion=info_sec.nombre,
                    trimestre_nombre=trimestre.nombre,
                    areas=tuple(areas_pdf),
                    situacion_final=sf,
                )
            )
            objeto_uuid = uuid.uuid4()
            ruta_objeto = f"libretas/{objeto_uuid}.pdf"
            storage.guardar_bytes(ruta_objeto, pdf_bytes, content_type="application/pdf")

            estado_doc = "publicado" if trimestre.libreta_publicada else "generado"
            self._repo.guardar_libreta(
                estudiante_id=est.estudiante_id,
                trimestre_id=trimestre.id,
                seccion_id=seccion_id,
                estado=estado_doc,
                ruta_storage_uuid=objeto_uuid,
                clave_idempotencia=clave,
                generada_en=ahora,
                publicada_en=ahora if trimestre.libreta_publicada else None,
            )
            generadas += 1

        return ResultadoLoteLibretasOut(
            trimestre_id=str(trimestre.id),
            seccion_id=str(seccion_id),
            generadas=generadas,
            reutilizadas=reutilizadas,
        )

    # --- Consulta y descarga de libretas (Estudiante / Apoderado, RF15, RF27, RF29) -------------

    def obtener_libretas_estudiante(self, estudiante_id: uuid.UUID) -> LibretasOut:
        anio = self._institucion.obtener_anio_vigente()
        trimestres = self._institucion.listar_trimestres_vigentes_info()
        libretas_bd = {lib.trimestreId: lib for lib in self._repo.listar_libretas_estudiante(estudiante_id)}

        ctx = (
            self._contexto().contexto_estudiantes(self._sesion, [estudiante_id]).get(estudiante_id)
            if (self._contexto_inyectado is not None or self._sesion is not None)
            else None
        )
        grado_seccion = ctx.grado_seccion if ctx else ""

        trimestres_out: list[TrimestreLibretaOut] = []
        for t in trimestres:
            lib = libretas_bd.get(t.id)
            areas_out: list[AreaLibretaOut] = []
            if t.libreta_publicada and lib is not None:
                info_sec = self._institucion.obtener_info_seccion(lib.seccionId)
                if not grado_seccion:
                    grado_seccion = f"{info_sec.grado}.° {info_sec.nivel} · {info_sec.letra}"
                catalogo = self._institucion.listar_catalogo_cneb_nivel(info_sec.nivel)
                niveles = self._evaluacion.listar_niveles_confirmados_seccion(lib.seccionId, t.id)
                niv_est = {
                    n["competencia_id"]: n for n in niveles if n["estudiante_id"] == estudiante_id and n["confirmado"]
                }
                for asig in catalogo:
                    areas_out.append(
                        AreaLibretaOut(
                            nombre=asig.nombre,
                            competencias=[
                                FilaLibretaCompetenciaOut(
                                    competencia=c.nombre,
                                    nivel=niv_est[c.id]["nivel"] if c.id in niv_est and niv_est[c.id]["nivel"] else "—",
                                    conclusion=niv_est[c.id]["conclusion"] if c.id in niv_est else "",
                                )
                                for c in asig.competencias
                            ],
                        )
                    )
            trimestres_out.append(
                TrimestreLibretaOut(
                    trimestre_id=t.numero,
                    nombre=t.nombre,
                    rango_fechas=_RANGOS_DEFECTO.get(t.numero, ""),
                    publicada=t.libreta_publicada,
                    fecha_publicacion=lib.publicadaEn.date().isoformat() if lib and lib.publicadaEn else None,
                    areas=areas_out,
                )
            )

        codigo_sf = self._evaluacion.obtener_situacion_final_estudiante(estudiante_id, anio.id)
        return LibretasOut(
            estudiante_id=str(estudiante_id),
            anio_escolar=anio.anio,
            grado_seccion=grado_seccion,
            trimestres=trimestres_out,
            situacion_final=SituacionFinalOut(
                calculada=codigo_sf is not None,
                codigo=codigo_sf,  # type: ignore[arg-type]
                etiqueta=reglas.etiqueta_situacion_final(codigo_sf),
            ),
        )

    def generar_descarga_libreta(
        self,
        actor: UsuarioAutenticado,
        *,
        estudiante_id: uuid.UUID,
        trimestre_numero: int,
        ip: str,
    ) -> UrlDescargaOut:
        """Emite una URL firmada temporal (900 s) si la libreta está publicada y generada (RF27, RF29)."""
        trimestre = self._institucion.obtener_trimestre_por_numero_o_id(trimestre_numero)
        reglas.validar_libreta_publicada(publicada=trimestre.libreta_publicada, nombre_trimestre=trimestre.nombre)

        libreta = self._repo.obtener_libreta(estudiante_id, trimestre.id)
        if libreta is None or libreta.rutaStorageUuid is None or libreta.estado not in {"generado", "publicado"}:
            raise DocumentoNoDisponibleError(
                f"La libreta PDF de {trimestre.nombre} aún no se encuentra generada para este estudiante."
            )

        nombre = reglas.nombre_archivo_libreta(trimestre.numero, str(estudiante_id))
        storage = self._storage or obtener_almacenamiento()
        firmada = storage.generar_url_firmada(
            f"libretas/{libreta.rutaStorageUuid}.pdf",
            nombre_descarga=nombre,
            ttl_segundos=TTL_URL_FIRMADA_SEGUNDOS,
        )
        self._registrar_log_acceso(
            "descargaLibreta",
            actor=actor,
            ip=ip,
            estudiante_id=str(estudiante_id),
            trimestre=trimestre.numero,
        )
        return UrlDescargaOut(
            url_firmada=firmada.url,
            expira_en_segundos=firmada.expira_en_segundos,
            nombre_archivo=nombre,
        )

    # --- Exportación SIAGIE y Actas: Docente vs Institucional (RF16, RC06, RF29) ----------------

    def obtener_resumen_siagie_docente(self, *, personal_id: uuid.UUID) -> ResumenSiagieDocenteOut:
        secciones = self._institucion.listar_secciones_de_docente_info(personal_id)
        trimestres = self._institucion.listar_trimestres_vigentes_info()
        asig_nombre = "Área curricular"
        if secciones:
            asig_nombre = self._institucion.obtener_asignatura_docente_en_seccion(personal_id, secciones[0].id).nombre

        salida_trimestres: list[TrimestreSiagieOut] = []
        for t in trimestres:
            secciones_out = [
                self._estado_seccion_siagie(sec, t, solo_asignatura_docente=personal_id) for sec in secciones
            ]
            salida_trimestres.append(
                TrimestreSiagieOut(
                    trimestre_id=t.numero,  # type: ignore[arg-type]
                    nombre=t.nombre,
                    cerrado=t.estado == "cerrado",
                    secciones=secciones_out,
                )
            )
        return ResumenSiagieDocenteOut(asignatura=asig_nombre, trimestres=salida_trimestres)

    def obtener_resumen_siagie_institucional(self) -> ResumenSiagieInstitucionalOut:
        secciones = self._institucion.listar_secciones_vigentes_info()
        trimestres = self._institucion.listar_trimestres_vigentes_info()
        salida_trimestres = [
            TrimestreSiagieOut(
                trimestre_id=t.numero,  # type: ignore[arg-type]
                nombre=t.nombre,
                cerrado=t.estado == "cerrado",
                secciones=[self._estado_seccion_siagie(sec, t, solo_asignatura_docente=None) for sec in secciones],
            )
            for t in trimestres
        ]
        return ResumenSiagieInstitucionalOut(alcance="Institucional", trimestres=salida_trimestres)

    def exportar_siagie_docente(
        self,
        actor: UsuarioAutenticado,
        *,
        personal_id: uuid.UUID,
        seccion_id: uuid.UUID,
        datos: SolicitudDescargaSiagieIn,
        ip: str,
    ) -> UrlDescargaOut:
        if not self._institucion.docente_asignado_a_seccion(personal_id, seccion_id):
            raise AlcanceExportacionDenegadoError("Solo puedes exportar secciones y asignaturas asignadas a tu carga.")
        return self._exportar_documento(
            actor,
            seccion_id=seccion_id,
            datos=datos,
            alcance=f"doc-{personal_id}",
            solo_asignatura_docente=personal_id,
            ip=ip,
        )

    def exportar_siagie_institucional(
        self,
        actor: UsuarioAutenticado,
        *,
        seccion_id: uuid.UUID,
        datos: SolicitudDescargaSiagieIn,
        ip: str,
    ) -> UrlDescargaOut:
        return self._exportar_documento(
            actor,
            seccion_id=seccion_id,
            datos=datos,
            alcance="institucional",
            solo_asignatura_docente=None,
            ip=ip,
        )

    # --- Internos -------------------------------------------------------------------------------

    def _estado_seccion_siagie(
        self, sec: Any, trimestre: Any, *, solo_asignatura_docente: uuid.UUID | None
    ) -> SeccionSiagieEstadoOut:
        estudiantes = self._matriculas.listar_estudiantes_activos_seccion(sec.id)
        if solo_asignatura_docente is not None:
            asigs = [self._institucion.obtener_asignatura_docente_en_seccion(solo_asignatura_docente, sec.id)]
        else:
            asigs = self._institucion.listar_catalogo_cneb_nivel(sec.nivel)
        comp_ids = {c.id for a in asigs for c in a.competencias}
        niveles = self._evaluacion.listar_niveles_confirmados_seccion(sec.id, trimestre.id)
        confirmadas_ids = {n["competencia_id"] for n in niveles if n["confirmado"] and n["competencia_id"] in comp_ids}
        total = len(comp_ids)
        confirmadas = len(confirmadas_ids)
        return SeccionSiagieEstadoOut(
            seccion_id=str(sec.id),
            nombre=sec.nombre,
            asignatura=asigs[0].nombre if solo_asignatura_docente is not None and asigs else None,
            estudiantes_total=len(estudiantes),
            competencias_confirmadas=confirmadas,
            competencias_total=total,
            listo_para_exportar=total > 0 and confirmadas == total,
        )

    def _exportar_documento(
        self,
        actor: UsuarioAutenticado,
        *,
        seccion_id: uuid.UUID,
        datos: SolicitudDescargaSiagieIn,
        alcance: str,
        solo_asignatura_docente: uuid.UUID | None,
        ip: str,
    ) -> UrlDescargaOut:
        sec = self._institucion.obtener_info_seccion(seccion_id)
        trimestre = self._institucion.obtener_trimestre_por_numero_o_id(datos.trimestre_id)
        estado_sec = self._estado_seccion_siagie(sec, trimestre, solo_asignatura_docente=solo_asignatura_docente)
        reglas.validar_cierre_completo_para_exportar(
            confirmadas=estado_sec.competencias_confirmadas,
            total=estado_sec.competencias_total,
            seccion=sec.nombre,
        )

        formato_bd = reglas.formato_ui_a_bd(datos.formato)
        clave = reglas.clave_idempotencia_exportacion(
            trimestre_id=trimestre.id,
            seccion_id=sec.id,
            formato=formato_bd,
            alcance=alcance,
            version_trimestre=trimestre.version,
        )
        storage = self._storage or obtener_almacenamiento()
        ext = "pdf" if datos.formato == "acta_preliminar" else "xlsx"
        content_type = (
            "application/pdf"
            if datos.formato == "acta_preliminar"
            else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )

        existente = self._repo.obtener_exportacion_por_clave(clave)
        if existente is not None and existente.rutaStorageUuid is not None and existente.estado == "generado":
            objeto_uuid = existente.rutaStorageUuid
        else:
            estudiantes = self._matriculas.listar_estudiantes_activos_seccion(sec.id)
            asigs = (
                [self._institucion.obtener_asignatura_docente_en_seccion(solo_asignatura_docente, sec.id)]
                if solo_asignatura_docente is not None
                else self._institucion.listar_catalogo_cneb_nivel(sec.nivel)
            )
            niveles = self._evaluacion.listar_niveles_confirmados_seccion(sec.id, trimestre.id)
            niv_mapa = {(n["estudiante_id"], n["competencia_id"]): n for n in niveles if n["confirmado"]}

            filas_excel: list[FilaEstudianteExcel] = []
            filas_acta: list[tuple[str, str, str, str]] = []
            for est in estudiantes:
                for asig in asigs:
                    for comp in asig.competencias:
                        n = niv_mapa.get((est.estudiante_id, comp.id))
                        niv_txt = n["nivel"] if n and n["nivel"] else "—"
                        concl_txt = n["conclusion"] if n else ""
                        filas_excel.append(
                            FilaEstudianteExcel(
                                codigo_siagie=est.codigo_siagie,
                                estudiante=est.nombre_completo,
                                area=asig.nombre,
                                competencia=comp.nombre,
                                nivel=niv_txt,
                                conclusion=concl_txt,
                            )
                        )
                        filas_acta.append((est.codigo_siagie, est.nombre_completo, asig.nombre, niv_txt))

            if datos.formato == "acta_preliminar":
                contenido = renderizar_acta_pdf(
                    institucion=self._nombre_institucion,
                    seccion=sec.nombre,
                    trimestre=trimestre.nombre,
                    filas=tuple(filas_acta),
                )
            else:
                contenido = generar_excel_siagie(seccion=sec.nombre, trimestre=trimestre.nombre, filas=filas_excel)

            objeto_uuid = uuid.uuid4()
            storage.guardar_bytes(f"exportaciones/{objeto_uuid}.{ext}", contenido, content_type=content_type)
            self._repo.guardar_exportacion(
                seccion_id=sec.id,
                trimestre_id=trimestre.id,
                solicitado_por_id=actor.id,
                formato=formato_bd,
                estado="generado",
                ruta_storage_uuid=objeto_uuid,
                clave_idempotencia=clave,
                generado_en=self._reloj(),
            )

        nombre = reglas.nombre_archivo_exportacion(datos.formato, trimestre.numero, sec.nombre)
        firmada = storage.generar_url_firmada(
            f"exportaciones/{objeto_uuid}.{ext}",
            nombre_descarga=nombre,
            ttl_segundos=TTL_URL_FIRMADA_SEGUNDOS,
        )
        evento = "exportacionActa" if datos.formato == "acta_preliminar" else "exportacionSiagie"
        self._registrar_log_acceso(
            evento,
            actor=actor,
            ip=ip,
            seccion_id=str(sec.id),
            trimestre=trimestre.numero,
            formato=datos.formato,
        )
        return UrlDescargaOut(
            url_firmada=firmada.url,
            expira_en_segundos=firmada.expira_en_segundos,
            nombre_archivo=nombre,
        )

    def _contexto(self) -> ContextoEscolar:
        return self._contexto_inyectado or obtener_contexto_escolar()

    @staticmethod
    def _registrar_log_acceso(evento: str, *, actor: UsuarioAutenticado, ip: str, **extra: Any) -> None:
        payload = {
            "evento": evento,
            "usuarioId": str(actor.id),
            "rol": etiqueta_rol(actor.rol),
            "ip": ip,
            **extra,
        }
        registro_accesos.info(json.dumps(payload, ensure_ascii=False))
