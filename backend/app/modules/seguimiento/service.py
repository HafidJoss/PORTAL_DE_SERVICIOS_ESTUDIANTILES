"""Capa de negocio compuesta del módulo de seguimiento sin caché en servidor (RF01, RF26, RF31, ADR-006, ADR-008)."""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

from app.core.ocupacion import ContextoEscolar, obtener_contexto_escolar
from app.modules.evaluacion.schemas import MensajeDocenteCreateIn, RespuestaMensajeIn
from app.modules.identidad.service import UsuarioAutenticado

from . import reglas
from .exceptions import CursoNoEncontradoError, SeccionSinAlcanceError
from .schemas import (
    AlertaDocenteOut,
    AnuncioSeccionCreateIn,
    ClaseHoyDocenteOut,
    CompetenciaCursoResumenOut,
    CursoDetalleOut,
    CursoResumenOut,
    DetalleAvanceSeccionOut,
    DetalleSeccionDocenteOut,
    DiaAgendaOut,
    DistribucionNivelItemOut,
    ElementoStreamSeccionOut,
    EntregaProximaOut,
    EstadoEscolar,
    EtapaTrimestreOut,
    InicioApoderadoOut,
    InicioDocenteOut,
    InicioEstudianteOut,
    IntegranteEquipoOut,
    KpiInicioOut,
    ListaAvanceSeccionesOut,
    ListaCursosOut,
    ListaSeccionesDocenteOut,
    MensajeBandejaApoderadoOut,
    MensajeBandejaDocenteOut,
    NovedadesVistoOut,
    NovedadItemOut,
    OperacionBandejaOut,
    RespuestaBandejaIn,
    RespuestaBandejaOut,
    ResumenAsistenciaApoderadoOut,
    ResumenAvanceSeccionOut,
    SeccionDocenteOut,
    StreamCursoOut,
)

_ROLES_AVANCE_INSTITUCIONAL = frozenset({"direccion", "secretariaAcademica", "administrador"})
_ESTADO_MATRICULA_A_UI: dict[str, EstadoEscolar] = {
    "activo": "Activo",
    "retirado": "Retirado",
    "trasladado": "Trasladado",
}


class RepositorioSeguimiento(Protocol):
    def obtener_ultima_visita(self, usuario_id: uuid.UUID, estudiante_id: uuid.UUID) -> datetime | None: ...
    def registrar_ultima_visita(self, usuario_id: uuid.UUID, estudiante_id: uuid.UUID, ahora: datetime) -> datetime: ...


class ServicioSeguimiento:
    """Composición en tiempo real sobre `evaluacion`, `asistencia`, `institucion` y `matriculas`."""

    def __init__(
        self,
        repositorio: RepositorioSeguimiento,
        *,
        institucion: Any,
        matriculas: Any,
        evaluacion: Any,
        asistencia: Any,
        contexto_escolar: ContextoEscolar | None = None,
        sesion: Any = None,
        reloj: Callable[[], datetime] | None = None,
    ) -> None:
        self._repo = repositorio
        self._institucion = institucion
        self._matriculas = matriculas
        self._evaluacion = evaluacion
        self._asistencia = asistencia
        self._contexto_inyectado = contexto_escolar
        self._sesion = sesion
        self._reloj = reloj or (lambda: datetime.now(UTC))

    # --- Estudiante: Inicio (cursor + ultimaVisita), Cursos y Detalle de Curso (RF26) -----------

    def obtener_inicio_estudiante(
        self,
        actor: UsuarioAutenticado,
        *,
        estudiante_id: uuid.UUID,
        cursor: str | None = None,
        limite: int = 20,
    ) -> InicioEstudianteOut:
        ahora = self._reloj()
        ctx = self._resolver_contexto_estudiante(estudiante_id)
        estado_escolar = self._estado_escolar(ctx)
        visita = self._repo.obtener_ultima_visita(actor.id, estudiante_id)
        seccion_id = ctx.seccion_id if ctx else None
        califs = self._calificaciones_estudiante(estudiante_id, seccion_id)
        acts = self._actividades_estudiante(estudiante_id, seccion_id)
        actividades_visibles, pendientes_visibles = self._filtrar_actividades_por_estado(acts, ctx)
        msgs = self._evaluacion.listar_mensajes_estudiante(actor, estudiante_id=estudiante_id)
        asist = self._asistencia.obtener_asistencia_mensual(estudiante_id, mes=ahora.month, anio=ahora.year)
        cursos_visibles = [] if self._sin_seccion_ni_calificaciones(ctx, califs) else califs.cursos

        items_ordenables: list[reglas.ItemOrdenable] = []
        fechas_novedades: list[datetime] = []
        base_ts = ahora - timedelta(hours=1)
        for idx, act in enumerate(actividades_visibles):
            ts = base_ts - timedelta(minutes=idx * 10)
            fechas_novedades.append(ts)
            items_ordenables.append(
                reglas.ItemOrdenable(
                    id=f"act:{act.id}",
                    fecha=ts,
                    payload=NovedadItemOut(
                        id=f"nov-act-{act.id}",
                        grupo="Recientes",
                        tipo="calificativo" if act.nivel else "recordatorio",
                        etiqueta="Calificativo" if act.nivel else "Actividad",
                        curso=act.curso,
                        titulo=act.titulo,
                        detalle=act.comentario or act.descripcion or act.estado,
                        nivel=act.nivel,
                        hora=act.asignada,
                        ruta_destino="/trabajos",
                    ),
                )
            )
        for idx, msg in enumerate(msgs.mensajes):
            ts = base_ts - timedelta(minutes=(len(actividades_visibles) + idx) * 10)
            fechas_novedades.append(ts)
            items_ordenables.append(
                reglas.ItemOrdenable(
                    id=f"msg:{msg.id}",
                    fecha=ts,
                    payload=NovedadItemOut(
                        id=f"nov-msg-{msg.id}",
                        grupo="Recientes",
                        tipo="mensaje",
                        etiqueta=msg.tipo,
                        curso=msg.curso,
                        titulo=msg.asunto,
                        detalle=msg.cuerpo,
                        hora=msg.fecha,
                        ruta_destino="/mensajes",
                    ),
                )
            )

        pagina, siguiente_cursor = reglas.paginar_por_cursor(items_ordenables, cursor=cursor, limite=limite)
        sin_ver = reglas.contar_novedades_sin_ver(fechas_novedades, ultima_visita=visita)

        entregas = (
            []
            if estado_escolar != "Activo"
            else [
                EntregaProximaOut(
                    id=a.id,
                    titulo=a.titulo,
                    curso=a.curso,
                    fecha_entrega=a.fecha_entrega or a.asignada,
                    estado_etiqueta="Pendiente",
                    urgente=a.urgente,
                )
                for a in actividades_visibles
                if a.estado == "pendiente"
            ]
        )

        return InicioEstudianteOut(
            estudiante_id=str(estudiante_id),
            grado_seccion=ctx.grado_seccion if ctx else "",
            estado_escolar=estado_escolar,
            ultima_visita=visita.isoformat() if visita else ahora.isoformat(),
            novedades_sin_ver=sin_ver,
            novedades=[it.payload for it in pagina],
            siguiente_cursor=siguiente_cursor,
            kpis=[
                KpiInicioOut(
                    clave="asistencia", etiqueta="Asistencia", valor=asist.kpis.porcentaje, subtitulo="Mes actual"
                ),
                KpiInicioOut(
                    clave="pendientes",
                    etiqueta="Pendientes",
                    valor=str(pendientes_visibles),
                    subtitulo="Actividades",
                ),
                KpiInicioOut(
                    clave="cursos", etiqueta="Cursos", valor=str(len(cursos_visibles)), subtitulo="Año vigente"
                ),
                KpiInicioOut(clave="mensajes", etiqueta="Sin leer", valor=str(msgs.sin_leer), subtitulo="Mensajes"),
            ],
            distribucion_niveles=self._distribucion_desde_cursos(cursos_visibles),
            agenda_semanal=[
                DiaAgendaOut(
                    etiqueta=["Lun", "Mar", "Mié", "Jue", "Vie"][i],
                    numero=ahora.day,
                    es_hoy=i == min(ahora.weekday(), 4),
                    asistencia="P",
                    eventos=[],
                )
                for i in range(5)
            ],
            proximas_entregas=entregas,
        )

    def marcar_novedades_vistas(self, actor: UsuarioAutenticado, *, estudiante_id: uuid.UUID) -> NovedadesVistoOut:
        ahora = self._repo.registrar_ultima_visita(actor.id, estudiante_id, self._reloj())
        return NovedadesVistoOut(visto=True, ultima_visita=ahora.isoformat())

    def listar_cursos_estudiante(self, estudiante_id: uuid.UUID) -> ListaCursosOut:
        ctx = self._resolver_contexto_estudiante(estudiante_id)
        estado_escolar = self._estado_escolar(ctx)
        seccion_id = ctx.seccion_id if ctx else None
        califs = self._calificaciones_estudiante(estudiante_id, seccion_id)
        if self._sin_seccion_ni_calificaciones(ctx, califs):
            return ListaCursosOut(
                grado_seccion=ctx.grado_seccion if ctx else "Sin sección",
                estado_escolar=estado_escolar,
                total_pendientes=0,
                cursos=[],
            )
        acts = self._actividades_estudiante(estudiante_id, seccion_id)
        actividades_visibles, pendientes_visibles = self._filtrar_actividades_por_estado(acts, ctx)
        pendientes_por_curso: dict[str, int] = {}
        if estado_escolar == "Activo":
            for a in actividades_visibles:
                if a.estado == "pendiente":
                    pendientes_por_curso[a.curso] = pendientes_por_curso.get(a.curso, 0) + 1

        cursos_out = [
            CursoResumenOut(
                asignatura_id=c.asignatura_id,
                nombre=c.nombre,
                docente=c.docente,
                rol_docente="Docente titular",
                horario="Horario vigente",
                horas_semanales=4,
                pendientes=pendientes_por_curso.get(c.nombre, 0),
                proximo_vencimiento=None,
                mini_niveles=[comp.trimestres[-1] for comp in c.competencias if comp.trimestres],
            )
            for c in califs.cursos
        ]
        return ListaCursosOut(
            grado_seccion=ctx.grado_seccion if ctx else "",
            estado_escolar=estado_escolar,
            total_pendientes=pendientes_visibles,
            cursos=cursos_out,
        )

    def obtener_detalle_curso(self, estudiante_id: uuid.UUID, *, asignatura_id: str) -> CursoDetalleOut:
        califs = self._evaluacion.obtener_calificaciones_estudiante(estudiante_id)
        curso = next((c for c in califs.cursos if c.asignatura_id == asignatura_id), None)
        if curso is None:
            raise CursoNoEncontradoError(f"No se encontró el curso '{asignatura_id}' para este estudiante.")
        ctx = self._resolver_contexto_estudiante(estudiante_id)
        return CursoDetalleOut(
            asignatura_id=curso.asignatura_id,
            nombre=curso.nombre,
            docente=curso.docente,
            rol_docente="Docente titular",
            horario="Horario vigente",
            horas_semanales=4,
            stream=[
                StreamCursoOut(
                    titulo=cal.titulo,
                    subtitulo=cal.competencia,
                    fecha=cal.fecha,
                    tipo=cal.tipo,
                    nivel=cal.nivel,
                    cuerpo=cal.comentario,
                )
                for cal in curso.calificativos_publicados
            ],
            competencias=[
                CompetenciaCursoResumenOut(nombre=comp.nombre, trimestres=comp.trimestres)
                for comp in curso.competencias
            ],
            equipo=[
                IntegranteEquipoOut(nombre=curso.docente, rol="Docente del área", grupo="docente"),
                IntegranteEquipoOut(
                    nombre=ctx.tutor if ctx and ctx.tutor else "Tutor(a) asignado(a)",
                    rol="Tutor de sección",
                    grupo="equipo_seccion",
                ),
            ],
        )

    # --- Apoderado: Inicio multi-hijo real por UUID (RF01, DA05) --------------------------------

    def obtener_inicio_apoderado(
        self, actor: UsuarioAutenticado, *, apoderado_id: str, estudiante_id: uuid.UUID
    ) -> InicioApoderadoOut:
        ahora = self._reloj()
        ctx = self._resolver_contexto_estudiante(estudiante_id)
        estado_escolar = self._estado_escolar(ctx)
        seccion_id = ctx.seccion_id if ctx else None
        acts = self._actividades_estudiante(estudiante_id, seccion_id)
        actividades_visibles, pendientes_visibles = self._filtrar_actividades_por_estado(acts, ctx)
        msgs = self._evaluacion.listar_mensajes_estudiante(actor, estudiante_id=estudiante_id)
        asist = self._asistencia.obtener_asistencia_mensual(estudiante_id, mes=ahora.month, anio=ahora.year)

        bandeja = [
            MensajeBandejaApoderadoOut(
                id=m.id,
                origen="docente",
                remitente=m.remitente,
                iniciales="DO",
                curso=m.curso,
                asunto=m.asunto,
                cuerpo=m.cuerpo,
                fecha=m.fecha,
                leido=not m.no_leido,
                requiere_confirmacion=True,
                lectura_confirmada=m.lectura_confirmada,
                etiqueta=m.tipo,
                ruta_destino="/mensajes",
            )
            for m in msgs.mensajes
        ]
        entregas = (
            []
            if estado_escolar != "Activo"
            else [
                EntregaProximaOut(
                    id=a.id,
                    titulo=a.titulo,
                    curso=a.curso,
                    fecha_entrega=a.fecha_entrega or a.asignada,
                    estado_etiqueta="Pendiente",
                    urgente=a.urgente,
                )
                for a in actividades_visibles
                if a.estado == "pendiente"
            ]
        )
        return InicioApoderadoOut(
            apoderado_id=apoderado_id,
            estudiante_id=str(estudiante_id),
            estudiante_nombre=str(estudiante_id),
            grado_seccion=ctx.grado_seccion if ctx else asist.seccion,
            estado_escolar=estado_escolar,
            sin_leer=msgs.sin_leer,
            pendientes_total=pendientes_visibles,
            asistencia_porcentaje=asist.kpis.porcentaje,
            mensajes_bandeja=bandeja,
            proximas_entregas=entregas,
            resumen_asistencia=ResumenAsistenciaApoderadoOut(
                porcentaje=asist.kpis.porcentaje,
                presentes=asist.kpis.presentes,
                tardanzas=asist.kpis.tardanzas,
                faltas=asist.kpis.faltas,
            ),
        )

    def confirmar_lectura_comunicado_apoderado(
        self, actor: UsuarioAutenticado, *, comunicado_id: uuid.UUID
    ) -> OperacionBandejaOut:
        self._evaluacion.confirmar_lectura_mensaje(actor, mensaje_id=comunicado_id)
        return OperacionBandejaOut(ok=True, mensaje="Lectura de comunicado confirmada.")

    # --- Docente: Inicio, bandeja, secciones y anuncios (RF04, RF25) ----------------------------

    def obtener_inicio_docente(self, actor: UsuarioAutenticado, *, personal_id: uuid.UUID) -> InicioDocenteOut:
        trimestre = self._institucion.obtener_trimestre_actual_info()
        secciones = self._institucion.listar_secciones_de_docente_info(personal_id)
        bandeja_doc = self._evaluacion.listar_mensajes_docente(actor, personal_id=personal_id)

        clases_hoy: list[ClaseHoyDocenteOut] = []
        alertas: list[AlertaDocenteOut] = []
        for idx, sec in enumerate(secciones):
            ests = self._matriculas.listar_estudiantes_activos_seccion(sec.id)
            clases_hoy.append(
                ClaseHoyDocenteOut(
                    seccion_id=str(sec.id),
                    seccion_nombre=sec.nombre,
                    aula=f"Aula {sec.nombre}",
                    estudiantes_total=len(ests),
                    hora_inicio=f"{8 + idx:02d}:00",
                    hora_fin=f"{9 + idx:02d}:30",
                    estado="En curso" if idx == 0 else "Siguiente",
                )
            )
            avance = self._evaluacion.resumen_avance_seccion(sec.id, trimestre.id)
            if avance["competencias_confirmadas"] == 0:
                alertas.append(
                    AlertaDocenteOut(
                        id=f"alerta-{sec.id}",
                        texto=f"{sec.nombre}: competencias pendientes de cierre en {trimestre.nombre}.",
                        severidad="warning",
                        seccion_id=str(sec.id),
                        destino_tab="cierre",
                    )
                )

        mensajes = [
            MensajeBandejaDocenteOut(
                id=m.id,
                origen="estudiante",
                remitente=m.destinatario,
                seccion_id=m.seccion_id,
                asunto=m.asunto,
                cuerpo=m.cuerpo,
                fecha=m.fecha,
                leido=True,
                puede_responder=True,
            )
            for m in bandeja_doc.enviados
        ]
        return InicioDocenteOut(
            docente_id=str(personal_id),
            trimestre_actual=trimestre.nombre,
            fecha_etiqueta=self._reloj().date().isoformat(),
            sin_leer=0,
            por_calificar_total=len(alertas),
            mensajes_bandeja=mensajes,
            clases_hoy=clases_hoy,
            notas_pendientes=[],
            alertas=alertas,
            etapas_trimestre=[
                EtapaTrimestreOut(nombre="Apertura", fecha="Mar", estado="completada"),
                EtapaTrimestreOut(nombre="En evaluación", fecha="Actual", estado="actual"),
                EtapaTrimestreOut(nombre="Cierre", fecha="Dic", estado="pendiente"),
            ],
        )

    def marcar_mensaje_bandeja_leido(
        self, actor: UsuarioAutenticado, *, mensaje_id: uuid.UUID
    ) -> OperacionBandejaOut:
        self._evaluacion.confirmar_lectura_mensaje(actor, mensaje_id=mensaje_id)
        return OperacionBandejaOut(ok=True, mensaje="Mensaje marcado como leído.")

    def responder_mensaje_bandeja(
        self, actor: UsuarioAutenticado, *, mensaje_id: uuid.UUID, datos: RespuestaBandejaIn
    ) -> RespuestaBandejaOut:
        resp = self._evaluacion.responder_mensaje(
            actor, mensaje_id=mensaje_id, datos=RespuestaMensajeIn(contenido=datos.texto)
        )
        return RespuestaBandejaOut(mensaje_id=resp.mensaje_id, texto=resp.contenido, fecha=resp.fecha)

    def listar_secciones_docente(self, *, personal_id: uuid.UUID) -> ListaSeccionesDocenteOut:
        anio = self._institucion.obtener_anio_vigente()
        trimestre = self._institucion.obtener_trimestre_actual_info()
        secciones = self._institucion.listar_secciones_de_docente_info(personal_id)
        asig_nombre = "Área curricular"
        nivel = "Secundaria"
        if secciones:
            asig = self._institucion.obtener_asignatura_docente_en_seccion(personal_id, secciones[0].id)
            asig_nombre = asig.nombre
            nivel = secciones[0].nivel

        salida: list[SeccionDocenteOut] = []
        total_est = 0
        for sec in secciones:
            ests = self._matriculas.listar_estudiantes_activos_seccion(sec.id)
            total_est += len(ests)
            asig = self._institucion.obtener_asignatura_docente_en_seccion(personal_id, sec.id)
            avance = self._evaluacion.resumen_avance_seccion(sec.id, trimestre.id)
            salida.append(
                SeccionDocenteOut(
                    seccion_id=str(sec.id),
                    nombre=sec.nombre,
                    asignatura=asig.nombre,
                    horario="Horario vigente",
                    aula=f"Aula {sec.nombre}",
                    tutor=sec.tutor_nombre,
                    estudiantes_total=len(ests),
                    competencias_confirmadas=avance["competencias_confirmadas"],
                    competencias_total=len(asig.competencias),
                    notas_pendientes=[],
                )
            )
        return ListaSeccionesDocenteOut(
            asignatura_nombre=asig_nombre,
            nivel_educativo=nivel,
            anio_escolar=anio.anio,
            total_estudiantes=total_est,
            secciones=salida,
        )

    def obtener_detalle_seccion_docente(
        self, *, personal_id: uuid.UUID, seccion_id: uuid.UUID
    ) -> DetalleSeccionDocenteOut:
        sec = self._institucion.obtener_info_seccion(seccion_id)
        trimestre = self._institucion.obtener_trimestre_actual_info()
        asig = self._institucion.obtener_asignatura_docente_en_seccion(personal_id, seccion_id)
        ests = self._matriculas.listar_estudiantes_activos_seccion(seccion_id)
        avance = self._evaluacion.resumen_avance_seccion(seccion_id, trimestre.id)
        return DetalleSeccionDocenteOut(
            seccion_id=str(sec.id),
            nombre=sec.nombre,
            asignatura=asig.nombre,
            nivel_educativo=sec.nivel,  # type: ignore[arg-type]
            horario="Horario vigente",
            aula=f"Aula {sec.nombre}",
            tutor=sec.tutor_nombre,
            estudiantes_total=len(ests),
            clases_registradas=avance["actividades_publicadas"],
            competencias_confirmadas=avance["competencias_confirmadas"],
            competencias_total=len(asig.competencias),
            distribucion_niveles=[],
            pendientes=[],
            stream=[],
        )

    def publicar_anuncio_seccion(
        self,
        actor: UsuarioAutenticado,
        *,
        personal_id: uuid.UUID,
        seccion_id: uuid.UUID,
        datos: AnuncioSeccionCreateIn,
    ) -> ElementoStreamSeccionOut:
        tipo_msg = "Tarea" if datos.tipo == "Tarea" else "Recordatorio"
        msg = self._evaluacion.enviar_mensaje_docente(
            actor,
            personal_id=personal_id,
            datos=MensajeDocenteCreateIn(
                tipo=tipo_msg,
                seccion_id=str(seccion_id),
                asunto=f"{datos.tipo} de sección",
                cuerpo=datos.texto,
            ),
        )
        return ElementoStreamSeccionOut(
            id=msg.id,
            tipo=datos.tipo,
            titulo=msg.asunto,
            subtitulo=msg.destinatario,
            fecha=msg.fecha,
            cuerpo=msg.cuerpo,
        )

    # --- Avance de calificaciones, asistencia y pendientes por sección (RF31, HU17, AC04) -------

    def listar_avance_secciones(
        self, actor: UsuarioAutenticado, *, personal_id: uuid.UUID | None
    ) -> ListaAvanceSeccionesOut:
        trimestre = self._institucion.obtener_trimestre_actual_info()
        secciones = self._secciones_en_alcance_rf31(actor, personal_id)
        resumenes = [self._construir_resumen_avance(sec, trimestre.id)[0] for sec in secciones]
        return ListaAvanceSeccionesOut(
            trimestre_actual=trimestre.nombre,
            total_secciones=len(resumenes),
            secciones=resumenes,
        )

    def obtener_detalle_avance_seccion(
        self, actor: UsuarioAutenticado, *, personal_id: uuid.UUID | None, seccion_id: uuid.UUID
    ) -> DetalleAvanceSeccionOut:
        trimestre = self._institucion.obtener_trimestre_actual_info()
        secciones = self._secciones_en_alcance_rf31(actor, personal_id)
        sec = next((s for s in secciones if s.id == seccion_id), None)
        if sec is None:
            raise SeccionSinAlcanceError(
                "No tienes alcance autorizado para consultar el avance de esta sección."
            )
        resumen, avance = self._construir_resumen_avance(sec, trimestre.id)
        return DetalleAvanceSeccionOut(
            trimestre_actual=trimestre.nombre,
            resumen=resumen,
            actividades_publicadas=avance["actividades_publicadas"],
            observaciones_total=avance["observaciones_total"],
        )

    # --- Internos -------------------------------------------------------------------------------

    def _secciones_en_alcance_rf31(self, actor: UsuarioAutenticado, personal_id: uuid.UUID | None) -> list[Any]:
        if actor.rol in _ROLES_AVANCE_INSTITUCIONAL:
            return list(self._institucion.listar_secciones_vigentes_info())
        if actor.rol == "docente" and personal_id is not None:
            todas = self._institucion.listar_secciones_vigentes_info()
            return [s for s in todas if s.tutor_id == personal_id]
        raise SeccionSinAlcanceError("Tu rol no tiene acceso al tablero de avance por sección (RF31).")

    def _construir_resumen_avance(
        self, sec: Any, trimestre_id: uuid.UUID
    ) -> tuple[ResumenAvanceSeccionOut, dict[str, int]]:
        ests = self._matriculas.listar_estudiantes_activos_seccion(sec.id)
        catalogo = self._institucion.listar_catalogo_cneb_nivel(sec.nivel)
        comp_total = sum(len(a.competencias) for a in catalogo)
        avance = self._evaluacion.resumen_avance_seccion(sec.id, trimestre_id)
        metricas = reglas.agregar_avance_seccion(
            competencias_confirmadas=avance["competencias_confirmadas"],
            competencias_total=comp_total,
            asistencias_presentes=len(ests),
            asistencias_totales=len(ests),
            pendientes_actividades=max(0, comp_total - avance["competencias_confirmadas"]),
        )
        resumen = ResumenAvanceSeccionOut(
            seccion_id=str(sec.id),
            nombre=sec.nombre,
            nivel=sec.nivel,
            grado=sec.grado,
            tutor=sec.tutor_nombre,
            estudiantes_total=len(ests),
            competencias_confirmadas=avance["competencias_confirmadas"],
            competencias_total=comp_total,
            porcentaje_avance_cierre=metricas["porcentaje_avance_cierre"],
            porcentaje_asistencia=metricas["porcentaje_asistencia"],
            pendientes_total=metricas["pendientes_total"],
        )
        return resumen, avance

    def _resolver_contexto_estudiante(self, estudiante_id: uuid.UUID):
        if self._contexto_inyectado is None and self._sesion is None:
            return None
        contexto = self._contexto_inyectado or obtener_contexto_escolar()
        return contexto.contexto_estudiantes(self._sesion, [estudiante_id]).get(estudiante_id)

    def _calificaciones_estudiante(self, estudiante_id: uuid.UUID, seccion_id: uuid.UUID | None):
        if seccion_id is not None:
            return self._evaluacion.obtener_calificaciones_estudiante(estudiante_id, seccion_id=seccion_id)
        return self._evaluacion.obtener_calificaciones_estudiante(estudiante_id)

    def _actividades_estudiante(self, estudiante_id: uuid.UUID, seccion_id: uuid.UUID | None):
        if seccion_id is not None:
            return self._evaluacion.listar_actividades_estudiante(estudiante_id, seccion_id=seccion_id)
        return self._evaluacion.listar_actividades_estudiante(estudiante_id)

    @staticmethod
    def _estado_escolar(ctx: Any) -> EstadoEscolar:
        if ctx is None:
            return "Activo"
        return _ESTADO_MATRICULA_A_UI.get(getattr(ctx, "estado_matricula", "activo"), "Activo")

    @staticmethod
    def _filtrar_actividades_por_estado(acts: Any, ctx: Any) -> tuple[list[Any], int]:
        if ctx is None or getattr(ctx, "estado_matricula", "activo") == "activo":
            return list(acts.actividades), int(acts.pendientes)
        corte: datetime | None = getattr(ctx, "fecha_cambio_estado", None)
        visibles: list[Any] = []
        for act in acts.actividades:
            publicada_en: datetime | None = getattr(act, "publicada_en", None)
            if corte is not None and publicada_en is not None and publicada_en > corte:
                continue
            if act.estado in {"pendiente", "vencido"}:
                continue
            visibles.append(act)
        return visibles, 0

    @staticmethod
    def _sin_seccion_ni_calificaciones(ctx: Any, califs: Any) -> bool:
        if ctx is None:
            return False
        sin_seccion = getattr(ctx, "seccion_id", None) is None and (
            not ctx.grado_seccion or ctx.grado_seccion.startswith("Sin sección")
        )
        if not sin_seccion:
            return False
        for curso in califs.cursos:
            if curso.calificativos_publicados:
                return False
            for comp in curso.competencias:
                if any(nivel != "—" for nivel in comp.trimestres):
                    return False
        return True

    @staticmethod
    def _distribucion_desde_cursos(cursos: list[Any]) -> list[DistribucionNivelItemOut]:
        conteo = {"AD": 0, "A": 0, "B": 0, "C": 0}
        for c in cursos:
            for comp in c.competencias:
                for niv in comp.trimestres:
                    if niv in conteo:
                        conteo[niv] += 1
        total = sum(conteo.values()) or 1
        etiquetas = {"AD": "Logro destacado", "A": "Logro esperado", "B": "En proceso", "C": "En inicio"}
        return [
            DistribucionNivelItemOut(
                nivel=niv,  # type: ignore[arg-type]
                nombre=etiquetas[niv],
                cantidad=cant,
                porcentaje=round((cant / total) * 100, 1),
            )
            for niv, cant in conteo.items()
        ]
