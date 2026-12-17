"""Capa de negocio del módulo de evaluación CNEB (RF05–RF08, RF18, RF22–RF25, RF28, ADR-008, ADR-009).

No importa FastAPI, `reportes` ni repositorios ajenos; tampoco hace commit (Unit of Work por petición).
"""

import uuid
from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Any, Protocol

from app.core.cola_tareas import ColaTareas, obtener_cola_tareas
from app.core.directorio import DirectorioPersonas, obtener_directorio
from app.core.roles import etiqueta_rol
from app.modules.identidad.service import UsuarioAutenticado

from . import reglas
from .exceptions import (
    ConflictoVersionError,
    RecursoEvaluacionNoEncontradoError,
    ValidacionCnebError,
)
from .schemas import (
    ActividadDocenteCreateIn,
    ActividadDocenteOut,
    ActividadOut,
    ActualizarNivelTrimestreIn,
    ActualizarResultadoIn,
    BandejaEnviadosDocenteOut,
    CalificacionesEstudianteOut,
    CalificativoPublicadoOut,
    CerrarTrimestreIn,
    CierreTrimestreOut,
    CodigoCompetencia,
    CompetenciaCatalogoOut,
    CompetenciaNivelOut,
    ConclusionOut,
    ConfirmacionCierreOut,
    ConfirmarCierreIn,
    CursoCalificacionesOut,
    DestinatarioEstudianteOut,
    EstudianteSeccionOut,
    LecturaConfirmadaOut,
    ListaActividadesOut,
    ListaMensajesOut,
    MensajeDocenteCreateIn,
    MensajeEnviadoDocenteOut,
    MensajeOut,
    NivelGuardadoDocenteOut,
    NivelTrimestreOut,
    NotasSesionPutIn,
    ObservacionDocenteCreateIn,
    ObservacionDocenteOut,
    PanelEvaluacionSeccionOut,
    RespuestaHiloOut,
    RespuestaMensajeIn,
    ResultadoActividadOut,
    SeccionDestinatariosOut,
    SesionClaseCreateIn,
    SesionClaseOut,
    SituacionFinalManualIn,
    SituacionFinalOut,
)

_MESES_CORTOS: tuple[str, ...] = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")
_ESTADO_TRIMESTRE_UI: dict[str, str] = {
    "aperturado": "Aperturado",
    "enEvaluacion": "En Evaluación",
    "cierrePreliminar": "Cierre Preliminar",
    "cerrado": "Cerrado",
}
_TIPO_MENSAJE_UI_A_BD: dict[str, str] = {
    "Tarea": "tarea",
    "Recordatorio": "recordatorio",
}
_TIPO_MENSAJE_BD_A_EST: dict[str, str] = {
    "tarea": "Tarea",
    "recordatorio": "Recordatorio",
    "observacionPositiva": "ObsPos",
    "observacionPorMejorar": "ObsMej",
    "aviso": "Recordatorio",
}
_TIPO_MENSAJE_BD_A_DOC: dict[str, str] = {
    "tarea": "Tarea",
    "recordatorio": "Recordatorio",
    "observacionPositiva": "Observación · Positiva",
    "observacionPorMejorar": "Observación · Por mejorar",
    "aviso": "Aviso",
}


class RepositorioEvaluacion(Protocol):
    def listar_actividades_seccion(self, seccion_id: uuid.UUID, trimestre_id: uuid.UUID | None = None) -> list[Any]: ...
    def obtener_actividad(self, actividad_id: uuid.UUID) -> Any | None: ...
    def crear_actividad(self, **datos: Any) -> Any: ...
    def publicar_actividad(self, actividad_id: uuid.UUID, ahora: datetime) -> Any | None: ...
    def crear_criterios_sesion(
        self, actividad_id: uuid.UUID, criterios: list[tuple[str, uuid.UUID | None]]
    ) -> list[Any]: ...
    def listar_criterios_por_actividades(self, actividad_ids: list[uuid.UUID]) -> list[Any]: ...
    def listar_resultados_por_actividades(self, actividad_ids: list[uuid.UUID]) -> list[Any]: ...
    def listar_resultados_estudiante(self, estudiante_id: uuid.UUID) -> list[Any]: ...
    def obtener_resultado(self, resultado_id: uuid.UUID) -> Any | None: ...
    def obtener_resultado_por_actividad_estudiante(
        self, actividad_id: uuid.UUID, estudiante_id: uuid.UUID
    ) -> Any | None: ...
    def guardar_resultado_actividad(self, **datos: Any) -> Any: ...
    def actualizar_resultado_optimista(
        self,
        resultado_id: uuid.UUID,
        version_esperada: int,
        *,
        nivel: str,
        comentario: str | None,
        calificado_en: datetime,
    ) -> Any | None: ...
    def guardar_calificaciones_criterio(self, resultado_id: uuid.UUID, pares: list[tuple[uuid.UUID, str]]) -> None: ...
    def listar_calificaciones_criterio_por_resultados(self, resultado_ids: list[uuid.UUID]) -> list[Any]: ...
    def listar_niveles_seccion_trimestre(self, seccion_id: uuid.UUID, trimestre_id: uuid.UUID) -> list[Any]: ...
    def listar_niveles_estudiante(self, estudiante_id: uuid.UUID, trimestre_ids: list[uuid.UUID]) -> list[Any]: ...
    def listar_niveles_trimestre(self, trimestre_id: uuid.UUID) -> list[Any]: ...
    def obtener_nivel_trimestre(self, nivel_id: uuid.UUID) -> Any | None: ...
    def obtener_nivel_por_clave(
        self, estudiante_id: uuid.UUID, competencia_id: uuid.UUID, trimestre_id: uuid.UUID
    ) -> Any | None: ...
    def guardar_nivel_trimestre(self, **datos: Any) -> Any: ...
    def actualizar_nivel_optimista(
        self,
        nivel_id: uuid.UUID,
        version_esperada: int,
        *,
        nivel: str,
        conclusion: str | None,
        estado: str,
        confirmado_por_id: uuid.UUID | None,
        confirmado_en: datetime | None,
    ) -> Any | None: ...
    def obtener_situacion_final(self, estudiante_id: uuid.UUID, anio_lectivo_id: uuid.UUID) -> Any | None: ...
    def guardar_situacion_final(self, **datos: Any) -> Any: ...
    def listar_observaciones_seccion(self, seccion_id: uuid.UUID, trimestre_id: uuid.UUID) -> list[Any]: ...
    def crear_observacion(self, **datos: Any) -> Any: ...
    def listar_mensajes_estudiante(self, seccion_id: uuid.UUID | None, estudiante_id: uuid.UUID) -> list[Any]: ...
    def listar_mensajes_autor(self, autor_id: uuid.UUID) -> list[Any]: ...
    def obtener_mensaje(self, mensaje_id: uuid.UUID) -> Any | None: ...
    def crear_mensaje(self, **datos: Any) -> Any: ...
    def confirmar_lectura(self, mensaje_id: uuid.UUID, usuario_id: uuid.UUID, ahora: datetime) -> bool: ...
    def listar_lecturas_usuario(self, usuario_id: uuid.UUID, mensaje_ids: list[uuid.UUID]) -> set[uuid.UUID]: ...
    def listar_respuestas_mensajes(self, mensaje_ids: list[uuid.UUID]) -> list[Any]: ...
    def crear_respuesta_mensaje(
        self, *, mensaje_id: uuid.UUID, autor_id: uuid.UUID, cuerpo: str, creado_en: datetime
    ) -> Any: ...


class _AuditoriaEvaluacion(Protocol):
    def registrar(
        self,
        *,
        tipo: str,
        entidad: str,
        antes: str | None,
        despues: str | None,
        usuario: str,
        rol: str,
        ip: str | None,
        usuario_id: uuid.UUID | None = None,
        entidad_id: uuid.UUID | None = None,
    ) -> Any: ...


def _iniciales(nombre_completo: str) -> str:
    partes = [p for p in nombre_completo.strip().split() if p]
    if not partes:
        return "ES"
    if len(partes) == 1:
        return partes[0][:2].upper()
    return f"{partes[0][0]}{partes[-1][0]}".upper()


def _fecha_corta(valor: date | datetime | None) -> str:
    if valor is None:
        return ""
    d = valor.date() if isinstance(valor, datetime) else valor
    return f"{d.day} {_MESES_CORTOS[d.month - 1]}"


def _parsear_fecha(texto: str, defecto: date) -> date:
    limpio = texto.strip()
    try:
        return date.fromisoformat(limpio[:10])
    except ValueError:
        return defecto


def _codigo_competencia_ui(indice: int) -> CodigoCompetencia:
    codigos: tuple[CodigoCompetencia, ...] = ("C1", "C2", "C3", "C4")
    return codigos[min(indice, 3)]


class ServicioEvaluacion:
    """Casos de uso de evaluación CNEB, seguimiento diario, hilos y cierre trimestral/anual."""

    def __init__(
        self,
        repositorio: RepositorioEvaluacion,
        *,
        institucion: Any,
        matriculas: Any,
        auditoria: _AuditoriaEvaluacion,
        cola_tareas: ColaTareas | None = None,
        sesion: Any = None,
        directorio: DirectorioPersonas | None = None,
        nombre_actor: Callable[[UsuarioAutenticado], str] | None = None,
        reloj: Callable[[], datetime] | None = None,
    ) -> None:
        self._repo = repositorio
        self._institucion = institucion
        self._matriculas = matriculas
        self._auditoria = auditoria
        self._cola = cola_tareas
        self._sesion = sesion
        self._directorio_inyectado = directorio
        self._nombre_actor_fn = nombre_actor
        self._reloj = reloj or (lambda: datetime.now(UTC))

    # --- Vistas de Estudiante / Apoderado (RF08, RF23, RF25) ------------------------------------

    def obtener_calificaciones_estudiante(
        self, estudiante_id: uuid.UUID, *, seccion_id: uuid.UUID | None = None
    ) -> CalificacionesEstudianteOut:
        trimestres = self._institucion.listar_trimestres_vigentes_info()
        actual = self._institucion.obtener_trimestre_actual_info()

        nivel_etiqueta = "Secundaria"
        tutor_nombre = "Docente asignado"
        if seccion_id is not None:
            info_sec = self._institucion.obtener_info_seccion(seccion_id)
            nivel_etiqueta = info_sec.nivel
            tutor_nombre = info_sec.tutor_nombre

        catalogo = self._institucion.listar_catalogo_cneb_nivel(nivel_etiqueta)
        niveles = self._repo.listar_niveles_estudiante(estudiante_id, [t.id for t in trimestres])
        niveles_por_comp_trim = {(n.competenciaId, n.trimestreId): n for n in niveles if n.estado == "publicada"}

        resultados = self._repo.listar_resultados_estudiante(estudiante_id)
        actividades_mapa: dict[uuid.UUID, Any] = {}
        for r in resultados:
            act = self._repo.obtener_actividad(r.actividadId)
            if act is not None and act.estado == "publicada":
                actividades_mapa[act.id] = act

        cursos: list[CursoCalificacionesOut] = []
        for asig in catalogo:
            comp_por_id = {c.id: c for c in asig.competencias}
            competencias_out: list[CompetenciaNivelOut] = []
            conclusiones_out: list[ConclusionOut] = []

            for comp in asig.competencias:
                fila_trims = []
                for num in (1, 2, 3):
                    t_obj = next((t for t in trimestres if t.numero == num), None)
                    reg_n = niveles_por_comp_trim.get((comp.id, t_obj.id)) if t_obj else None
                    if reg_n and reg_n.nivel:
                        nivel_ui = reglas.nivel_bd_a_ui(reg_n.nivel)
                        fila_trims.append(nivel_ui)
                        if reg_n.conclusionDescriptiva and t_obj is not None:
                            conclusiones_out.append(
                                ConclusionOut(
                                    trimestre=t_obj.nombre,
                                    competencia=comp.nombre,
                                    nivel=nivel_ui,  # type: ignore[arg-type]
                                    texto=reg_n.conclusionDescriptiva,
                                )
                            )
                    else:
                        fila_trims.append("—")
                competencias_out.append(
                    CompetenciaNivelOut(
                        nombre=comp.nombre,
                        trimestres=fila_trims,  # type: ignore[arg-type]
                        en_evaluacion_t3=actual.numero == 3 and actual.estado != "cerrado",
                    )
                )

            calificativos_out: list[CalificativoPublicadoOut] = []
            for r in resultados:
                act = actividades_mapa.get(r.actividadId)
                if act is None or act.asignaturaId != asig.id or not r.nivel:
                    continue
                comp_obj = comp_por_id.get(act.competenciaId) if act.competenciaId else None
                calificativos_out.append(
                    CalificativoPublicadoOut(
                        id=str(act.id),
                        tipo="sesion_clase" if act.tipo == "sesionClase" else "trabajo",
                        titulo=act.titulo,
                        fecha=_fecha_corta(act.fechaActividad),
                        competencia=comp_obj.nombre if comp_obj else asig.nombre,
                        nivel=reglas.nivel_bd_a_ui(r.nivel),  # type: ignore[arg-type]
                        comentario=r.comentario or "",
                    )
                )

            cursos.append(
                CursoCalificacionesOut(
                    asignatura_id=str(asig.id),
                    nombre=asig.nombre,
                    docente=tutor_nombre,
                    competencias=competencias_out,
                    conclusiones=conclusiones_out,
                    calificativos_publicados=calificativos_out,
                )
            )

        return CalificacionesEstudianteOut(
            trimestre_actual=actual.numero,
            estado_trimestre=_ESTADO_TRIMESTRE_UI.get(actual.estado, actual.estado),
            criterio_sugerencia="mediana_capacidades",
            cursos=cursos,
        )

    def listar_actividades_estudiante(
        self, estudiante_id: uuid.UUID, *, seccion_id: uuid.UUID | None = None
    ) -> ListaActividadesOut:
        hoy = self._reloj().date()
        resultados = self._repo.listar_resultados_estudiante(estudiante_id)
        res_por_act = {r.actividadId: r for r in resultados}

        actividades = (
            [a for a in self._repo.listar_actividades_seccion(seccion_id) if a.estado == "publicada"]
            if seccion_id is not None
            else [
                act
                for aid in res_por_act
                if (act := self._repo.obtener_actividad(aid)) is not None and act.estado == "publicada"
            ]
        )

        catalogo = self._institucion.listar_catalogo_cneb_nivel(
            "Secundaria"
        ) + self._institucion.listar_catalogo_cneb_nivel("Primaria")
        asig_por_id = {a.id: a for a in catalogo}
        comp_por_id = {c.id: c for a in catalogo for c in a.competencias}

        salida: list[ActividadOut] = []
        pendientes = 0
        vencen_pronto = 0
        for act in actividades:
            res = res_por_act.get(act.id)
            asig = asig_por_id.get(act.asignaturaId)
            comp = comp_por_id.get(act.competenciaId) if act.competenciaId else None
            capacidad_nombre = comp.capacidades[0][1] if comp and comp.capacidades else ""
            estado_ui = res.estado if res is not None else "pendiente"
            urgente = False
            if estado_ui == "pendiente":
                pendientes += 1
                if act.fechaEntrega is not None:
                    dias = (act.fechaEntrega - hoy).days
                    if dias < 0:
                        estado_ui = "vencido"
                    elif dias <= 7:
                        urgente = True
                        vencen_pronto += 1

            salida.append(
                ActividadOut(
                    id=str(act.id),
                    tipo="sesion_clase" if act.tipo == "sesionClase" else "trabajo",
                    titulo=act.titulo,
                    curso=asig.nombre if asig else "Área curricular",
                    asignada=_fecha_corta(act.fechaActividad),
                    fecha_entrega=_fecha_corta(act.fechaEntrega) if act.fechaEntrega else None,
                    estado=estado_ui,  # type: ignore[arg-type]
                    urgente=urgente,
                    competencia=comp.nombre if comp else "",
                    capacidad=capacidad_nombre,
                    descripcion=act.descripcion or "",
                    nivel=reglas.nivel_bd_a_ui(res.nivel) if res and res.nivel else None,  # type: ignore[arg-type]
                    comentario=res.comentario or "" if res else "",
                    publicada_en=getattr(act, "publicadaEn", None) or getattr(act, "creadoEn", None),
                )
            )

        return ListaActividadesOut(pendientes=pendientes, vencen_pronto=vencen_pronto, actividades=salida)

    def listar_mensajes_estudiante(
        self,
        actor: UsuarioAutenticado,
        *,
        estudiante_id: uuid.UUID,
        seccion_id: uuid.UUID | None = None,
    ) -> ListaMensajesOut:
        mensajes = self._repo.listar_mensajes_estudiante(seccion_id, estudiante_id)
        mids = [m.id for m in mensajes]
        leidos = self._repo.listar_lecturas_usuario(actor.id, mids) if mids else set()
        respuestas = self._repo.listar_respuestas_mensajes(mids) if mids else []
        resp_por_msg: dict[uuid.UUID, list[Any]] = {}
        for r in respuestas:
            resp_por_msg.setdefault(r.mensajeId, []).append(r)

        salida: list[MensajeOut] = []
        sin_leer = 0
        for m in mensajes:
            confirmado = m.id in leidos
            if not confirmado:
                sin_leer += 1
            salida.append(
                MensajeOut(
                    id=str(m.id),
                    tipo=_TIPO_MENSAJE_BD_A_EST.get(m.tipo, "Recordatorio"),  # type: ignore[arg-type]
                    remitente="Docente",
                    curso="Comunicación escolar",
                    asunto=m.asunto,
                    fecha=_fecha_corta(m.publicadoEn or m.creadoEn),
                    fecha_larga=_fecha_corta(m.publicadoEn or m.creadoEn),
                    destinatarios="Individual" if m.estudianteId else "Toda la sección",
                    cuerpo=m.cuerpo,
                    actividad_id=None,
                    no_leido=not confirmado,
                    lectura_confirmada=confirmado,
                    respuestas=[
                        RespuestaHiloOut(
                            id=str(r.id),
                            mensaje_id=str(m.id),
                            autor="Usuario",
                            rol_autor="Participante",
                            contenido=r.cuerpo,
                            fecha=_fecha_corta(r.creadoEn),
                        )
                        for r in resp_por_msg.get(m.id, [])
                    ],
                )
            )
        return ListaMensajesOut(sin_leer=sin_leer, mensajes=salida)

    def confirmar_lectura_mensaje(self, actor: UsuarioAutenticado, *, mensaje_id: uuid.UUID) -> LecturaConfirmadaOut:
        mensaje = self._repo.obtener_mensaje(mensaje_id)
        if mensaje is None:
            raise RecursoEvaluacionNoEncontradoError(f"No existe el mensaje '{mensaje_id}'.")
        self._repo.confirmar_lectura(mensaje.id, actor.id, self._reloj())
        return LecturaConfirmadaOut(mensaje_id=str(mensaje.id), lectura_confirmada=True)

    def responder_mensaje(
        self, actor: UsuarioAutenticado, *, mensaje_id: uuid.UUID, datos: RespuestaMensajeIn
    ) -> RespuestaHiloOut:
        mensaje = self._repo.obtener_mensaje(mensaje_id)
        if mensaje is None:
            raise RecursoEvaluacionNoEncontradoError(f"No existe el mensaje '{mensaje_id}'.")
        texto = datos.contenido.strip()
        if not texto:
            raise ValidacionCnebError("El contenido de la respuesta no puede estar vacío.")
        ahora = self._reloj()
        resp = self._repo.crear_respuesta_mensaje(
            mensaje_id=mensaje.id, autor_id=actor.id, cuerpo=texto, creado_en=ahora
        )
        return RespuestaHiloOut(
            id=str(resp.id),
            mensaje_id=str(mensaje.id),
            autor=self._resolver_nombre_actor(actor),
            rol_autor=etiqueta_rol(actor.rol),
            contenido=resp.cuerpo,
            fecha=_fecha_corta(ahora),
        )

    # --- Flujo Docente: panel, sesiones K1..K4, actividades, cierre y observaciones --------------

    def obtener_panel_docente(
        self, *, personal_id: uuid.UUID, seccion_id: uuid.UUID
    ) -> PanelEvaluacionSeccionOut:
        info_sec = self._institucion.obtener_info_seccion(seccion_id)
        trimestre = self._institucion.obtener_trimestre_actual_info()
        asig = self._institucion.obtener_asignatura_docente_en_seccion(personal_id, seccion_id)
        estudiantes = self._matriculas.listar_estudiantes_activos_seccion(seccion_id)
        idx_por_est = {e.estudiante_id: i for i, e in enumerate(estudiantes)}

        actividades = self._repo.listar_actividades_seccion(seccion_id, trimestre.id)
        act_ids = [a.id for a in actividades]
        criterios = self._repo.listar_criterios_por_actividades(act_ids) if act_ids else []
        resultados = self._repo.listar_resultados_por_actividades(act_ids) if act_ids else []
        res_ids = [r.id for r in resultados]
        califs = self._repo.listar_calificaciones_criterio_por_resultados(res_ids) if res_ids else []
        observaciones = self._repo.listar_observaciones_seccion(seccion_id, trimestre.id)
        niveles = self._repo.listar_niveles_seccion_trimestre(seccion_id, trimestre.id)

        codigo_por_comp_id = {c.id: _codigo_competencia_ui(i) for i, c in enumerate(asig.competencias)}
        crits_por_act: dict[uuid.UUID, list[Any]] = {}
        for cr in criterios:
            crits_por_act.setdefault(cr.actividadId, []).append(cr)
        res_por_act: dict[uuid.UUID, list[Any]] = {}
        for r in resultados:
            res_por_act.setdefault(r.actividadId, []).append(r)
        califs_por_res: dict[uuid.UUID, dict[uuid.UUID, str]] = {}
        for cal in califs:
            califs_por_res.setdefault(cal.resultadoActividadId, {})[cal.criterioSesionId] = reglas.nivel_bd_a_ui(
                cal.nivel
            )

        sesiones_out: list[SesionClaseOut] = []
        trabajos_out: list[ActividadDocenteOut] = []
        for act in actividades:
            cod_comp = codigo_por_comp_id.get(act.competenciaId, "C1") if act.competenciaId else "C1"
            if act.tipo == "sesionClase":
                lista_c = sorted(crits_por_act.get(act.id, []), key=lambda c: c.orden)
                notas_mapa: dict[str, list[str]] = {}
                for r in res_por_act.get(act.id, []):
                    idx = idx_por_est.get(r.estudianteId)
                    if idx is None:
                        continue
                    mapa_c = califs_por_res.get(r.id, {})
                    notas_mapa[str(idx)] = [mapa_c.get(c.id, "") for c in lista_c]
                sesiones_out.append(
                    SesionClaseOut(
                        id=str(act.id),
                        competencia=cod_comp,
                        capacidad_idx=0,
                        tema=act.titulo,
                        evidencia=act.descripcion or "",
                        fecha=_fecha_corta(act.fechaActividad),
                        criterios=[c.descripcion for c in lista_c],
                        notas_por_estudiante=notas_mapa,
                        ajustes_manuales={},
                        estado="registrada" if act.estado == "publicada" else "pendiente",
                    )
                )
            else:
                trabajos_out.append(
                    ActividadDocenteOut(
                        id=str(act.id),
                        titulo=act.titulo,
                        fecha_entrega=_fecha_corta(act.fechaEntrega or act.fechaActividad),
                        competencia=cod_comp,
                        descripcion=act.descripcion or "",
                        estado="publicada" if act.estado == "publicada" else "borrador",
                    )
                )

        obs_por_est: dict[uuid.UUID, int] = {}
        obs_out: list[ObservacionDocenteOut] = []
        for o in observaciones:
            obs_por_est[o.estudianteId] = obs_por_est.get(o.estudianteId, 0) + 1
            idx = idx_por_est.get(o.estudianteId, 0)
            obs_out.append(
                ObservacionDocenteOut(
                    id=str(o.id),
                    estudiante_idx=idx,
                    tipo="Positiva" if o.tipo == "positiva" else "Por mejorar",
                    texto=o.descripcion,
                    fecha=_fecha_corta(o.publicadaEn),
                )
            )

        cierres_por_comp: dict[CodigoCompetencia, list[Any]] = {}
        for n in niveles:
            cod = codigo_por_comp_id.get(n.competenciaId)
            if cod is not None:
                cierres_por_comp.setdefault(cod, []).append(n)
        cierres_out: list[NivelGuardadoDocenteOut] = []
        for cod, lista_n in cierres_por_comp.items():
            cierres_out.append(
                NivelGuardadoDocenteOut(
                    competencia=cod,
                    confirmada=all(n.estado == "publicada" for n in lista_n) and len(lista_n) > 0,
                    niveles_por_estudiante={
                        str(idx_por_est[n.estudianteId]): reglas.nivel_bd_a_ui(n.nivel)
                        for n in lista_n
                        if n.estudianteId in idx_por_est and n.nivel
                    },
                    conclusiones_por_estudiante={
                        str(idx_por_est[n.estudianteId]): n.conclusionDescriptiva or ""
                        for n in lista_n
                        if n.estudianteId in idx_por_est and n.conclusionDescriptiva
                    },
                )
            )

        return PanelEvaluacionSeccionOut(
            seccion_id=str(info_sec.id),
            seccion_nombre=info_sec.nombre,
            asignatura_nombre=asig.nombre,
            nivel_educativo=info_sec.nivel,  # type: ignore[arg-type]
            competencias=[
                CompetenciaCatalogoOut(
                    codigo=_codigo_competencia_ui(i),
                    nombre=c.nombre,
                    capacidades=[cap_nombre for _, cap_nombre in c.capacidades],
                )
                for i, c in enumerate(asig.competencias[:4])
            ],
            estudiantes=[
                EstudianteSeccionOut(
                    indice=i,
                    codigo=e.codigo_siagie,
                    nombre=e.nombre_completo,
                    iniciales=_iniciales(e.nombre_completo),
                    observaciones_total=obs_por_est.get(e.estudiante_id, 0),
                )
                for i, e in enumerate(estudiantes)
            ],
            sesiones=sesiones_out,
            actividades=trabajos_out,
            cierres=cierres_out,
            observaciones=obs_out,
        )

    def crear_sesion_clase(
        self, *, personal_id: uuid.UUID, seccion_id: uuid.UUID, datos: SesionClaseCreateIn
    ) -> SesionClaseOut:
        trimestre = self._institucion.obtener_trimestre_actual_info()
        reglas.validar_permiso_etapa_trimestre(trimestre.estado, "seguimiento_diario")
        asig = self._institucion.obtener_asignatura_docente_en_seccion(personal_id, seccion_id)
        comp = self._resolver_competencia(asig, datos.competencia)
        cap_id = comp.capacidades[datos.capacidad_idx][0] if datos.capacidad_idx < len(comp.capacidades) else None
        fecha = _parsear_fecha(datos.fecha, self._reloj().date())

        act = self._repo.crear_actividad(
            seccionId=seccion_id,
            asignaturaId=asig.id,
            trimestreId=trimestre.id,
            docenteId=personal_id,
            competenciaId=comp.id,
            tipo="sesionClase",
            titulo=datos.tema,
            descripcion=datos.evidencia.strip() or None,
            fechaActividad=fecha,
            estado="borrador",
        )
        crits = self._repo.crear_criterios_sesion(act.id, [(c, cap_id) for c in datos.criterios])
        return SesionClaseOut(
            id=str(act.id),
            competencia=datos.competencia,
            capacidad_idx=datos.capacidad_idx,
            tema=act.titulo,
            evidencia=act.descripcion or "",
            fecha=_fecha_corta(act.fechaActividad),
            criterios=[c.descripcion for c in crits],
            notas_por_estudiante={},
            ajustes_manuales={},
            estado="pendiente",
        )

    def guardar_notas_sesion(
        self,
        actor: UsuarioAutenticado,
        *,
        personal_id: uuid.UUID,
        seccion_id: uuid.UUID,
        sesion_id: uuid.UUID,
        datos: NotasSesionPutIn,
        ip: str,
    ) -> SesionClaseOut:
        trimestre = self._institucion.obtener_trimestre_actual_info()
        reglas.validar_permiso_etapa_trimestre(trimestre.estado, "seguimiento_diario")
        act = self._repo.obtener_actividad(sesion_id)
        if act is None or act.seccionId != seccion_id or act.tipo != "sesionClase":
            raise RecursoEvaluacionNoEncontradoError(f"No existe la sesión '{sesion_id}' en esta sección.")

        estudiantes = self._matriculas.listar_estudiantes_activos_seccion(seccion_id)
        criterios = sorted(self._repo.listar_criterios_por_actividades([act.id]), key=lambda c: c.orden)
        ya_publicada = act.estado == "publicada"

        if datos.publicar:
            for idx in range(len(estudiantes)):
                fila = datos.notas_por_estudiante.get(str(idx), [])
                if len(fila) != len(criterios) or any(not n for n in fila):
                    raise ValidacionCnebError(
                        "Debes completar los cuatro criterios (K1..K4) de todos los estudiantes antes de publicar."
                    )

        ahora = self._reloj()
        for idx, est in enumerate(estudiantes):
            clave = str(idx)
            fila = datos.notas_por_estudiante.get(clave, [])
            if not fila:
                continue
            niveles_validados = [reglas.nivel_ui_a_bd(n) for n in fila if n]
            ajuste = datos.ajustes_manuales.get(clave)
            if ajuste:
                nivel_final_bd = reglas.nivel_ui_a_bd(ajuste)
            else:
                mediana = reglas.calcular_mediana_cualitativa(niveles_validados)
                nivel_final_bd = reglas.nivel_ui_a_bd(mediana) if mediana else None

            previo = self._repo.obtener_resultado_por_actividad_estudiante(act.id, est.estudiante_id)
            nivel_anterior = reglas.nivel_bd_a_ui(previo.nivel) if previo and previo.nivel else None

            resultado = self._repo.guardar_resultado_actividad(
                actividad_id=act.id,
                estudiante_id=est.estudiante_id,
                estado="calificado" if nivel_final_bd else "pendiente",
                nivel=nivel_final_bd,
                comentario=previo.comentario if previo else None,
                calificado_en=ahora if nivel_final_bd else None,
            )
            pares = [
                (criterios[i].id, reglas.nivel_ui_a_bd(fila[i]))
                for i in range(min(len(criterios), len(fila)))
                if fila[i]
            ]
            if pares:
                self._repo.guardar_calificaciones_criterio(resultado.id, pares)

            if (
                ya_publicada
                and nivel_final_bd
                and nivel_anterior
                and nivel_anterior != reglas.nivel_bd_a_ui(nivel_final_bd)
            ):
                self._auditar(
                    actor,
                    tipo="Calificativo",
                    entidad=f"Sesión · {act.titulo}",
                    antes=nivel_anterior,
                    despues=reglas.nivel_bd_a_ui(nivel_final_bd),
                    ip=ip,
                    entidad_id=resultado.id,
                )

        if datos.publicar and not ya_publicada:
            self._repo.publicar_actividad(act.id, ahora)
            act.estado = "publicada"

        return SesionClaseOut(
            id=str(act.id),
            competencia="C1",
            capacidad_idx=0,
            tema=act.titulo,
            evidencia=act.descripcion or "",
            fecha=_fecha_corta(act.fechaActividad),
            criterios=[c.descripcion for c in criterios],
            notas_por_estudiante=datos.notas_por_estudiante,
            ajustes_manuales=datos.ajustes_manuales,
            estado="registrada" if act.estado == "publicada" else "pendiente",
        )

    def crear_actividad(
        self, *, personal_id: uuid.UUID, seccion_id: uuid.UUID, datos: ActividadDocenteCreateIn
    ) -> ActividadDocenteOut:
        trimestre = self._institucion.obtener_trimestre_actual_info()
        reglas.validar_permiso_etapa_trimestre(trimestre.estado, "seguimiento_diario")
        asig = self._institucion.obtener_asignatura_docente_en_seccion(personal_id, seccion_id)
        comp = self._resolver_competencia(asig, datos.competencia)
        ahora = self._reloj()
        fecha_entrega = _parsear_fecha(datos.fecha_entrega, ahora.date())
        act = self._repo.crear_actividad(
            seccionId=seccion_id,
            asignaturaId=asig.id,
            trimestreId=trimestre.id,
            docenteId=personal_id,
            competenciaId=comp.id,
            tipo="trabajo",
            titulo=datos.titulo,
            descripcion=datos.descripcion.strip() or None,
            fechaActividad=ahora.date(),
            fechaEntrega=fecha_entrega,
            estado=datos.estado,
            publicadaEn=ahora if datos.estado == "publicada" else None,
        )
        return ActividadDocenteOut(
            id=str(act.id),
            titulo=act.titulo,
            fecha_entrega=_fecha_corta(act.fechaEntrega or act.fechaActividad),
            competencia=datos.competencia,
            descripcion=act.descripcion or "",
            estado="publicada" if act.estado == "publicada" else "borrador",
        )

    def publicar_actividad(self, *, personal_id: uuid.UUID, actividad_id: uuid.UUID) -> ActividadDocenteOut:
        act = self._repo.obtener_actividad(actividad_id)
        if act is None:
            raise RecursoEvaluacionNoEncontradoError(f"No existe la actividad '{actividad_id}'.")
        if not self._institucion.docente_asignado_a_seccion(personal_id, act.seccionId):
            raise RecursoEvaluacionNoEncontradoError(f"No tienes permiso sobre la actividad '{actividad_id}'.")
        trimestre = self._institucion.obtener_trimestre_actual_info()
        reglas.validar_permiso_etapa_trimestre(trimestre.estado, "seguimiento_diario")
        actualizada = self._repo.publicar_actividad(act.id, self._reloj())
        assert actualizada is not None
        return ActividadDocenteOut(
            id=str(actualizada.id),
            titulo=actualizada.titulo,
            fecha_entrega=_fecha_corta(actualizada.fechaEntrega or actualizada.fechaActividad),
            competencia="C1",
            descripcion=actualizada.descripcion or "",
            estado="publicada",
        )

    def confirmar_cierre_competencia(
        self,
        actor: UsuarioAutenticado,
        *,
        personal_id: uuid.UUID,
        seccion_id: uuid.UUID,
        datos: ConfirmarCierreIn,
        ip: str,
    ) -> ConfirmacionCierreOut:
        trimestre = self._institucion.obtener_trimestre_actual_info()
        reglas.validar_permiso_etapa_trimestre(trimestre.estado, "cierre_competencia")
        info_sec = self._institucion.obtener_info_seccion(seccion_id)
        asig = self._institucion.obtener_asignatura_docente_en_seccion(personal_id, seccion_id)
        comp = self._resolver_competencia(asig, datos.competencia)
        estudiantes = self._matriculas.listar_estudiantes_activos_seccion(seccion_id)

        trimestres = self._institucion.listar_trimestres_vigentes_info()
        trim_anterior = next((t for t in trimestres if t.numero == trimestre.numero - 1), None)

        ahora = self._reloj()
        confirmados = 0
        for fila in datos.filas:
            if not fila.nivel:
                continue
            if fila.estudiante_idx >= len(estudiantes):
                raise ValidacionCnebError(f"Índice de estudiante fuera de nómina: {fila.estudiante_idx}.")
            est = estudiantes[fila.estudiante_idx]
            nivel_ant_trim = None
            if trim_anterior is not None:
                prev_t = self._repo.obtener_nivel_por_clave(est.estudiante_id, comp.id, trim_anterior.id)
                if prev_t and prev_t.nivel:
                    nivel_ant_trim = reglas.nivel_bd_a_ui(prev_t.nivel)

            conclusion_validada = reglas.validar_conclusion_descriptiva(
                nivel_educativo=datos.nivel_educativo or info_sec.nivel,
                nivel_actual=fila.nivel,
                conclusion=fila.conclusion,
                nivel_trimestre_anterior=nivel_ant_trim,
            )
            nivel_bd = reglas.nivel_ui_a_bd(fila.nivel)
            existente = self._repo.obtener_nivel_por_clave(est.estudiante_id, comp.id, trimestre.id)
            antes_ui = reglas.nivel_bd_a_ui(existente.nivel) if existente and existente.nivel else None
            estaba_publicado = existente is not None and existente.estado == "publicada"

            guardado = self._repo.guardar_nivel_trimestre(
                estudiante_id=est.estudiante_id,
                competencia_id=comp.id,
                trimestre_id=trimestre.id,
                seccion_id=seccion_id,
                nivel_sugerido=existente.nivelSugerido if existente else nivel_bd,
                nivel=nivel_bd,
                conclusion=conclusion_validada or None,
                estado="publicada",
                confirmado_por_id=personal_id,
                confirmado_en=ahora,
            )
            if estaba_publicado and (
                antes_ui != fila.nivel or (existente.conclusionDescriptiva or "") != conclusion_validada
            ):
                self._auditar(
                    actor,
                    tipo="Nivel",
                    entidad=f"Nivel {trimestre.nombre} · {comp.codigo}",
                    antes=antes_ui or "—",
                    despues=fila.nivel,
                    ip=ip,
                    entidad_id=guardado.id,
                )
            confirmados += 1

        return ConfirmacionCierreOut(
            seccion_id=str(seccion_id),
            competencia=datos.competencia,
            confirmada=True,
            total_confirmados=confirmados,
        )

    def registrar_observacion(
        self, *, personal_id: uuid.UUID, seccion_id: uuid.UUID, datos: ObservacionDocenteCreateIn
    ) -> ObservacionDocenteOut:
        trimestre = self._institucion.obtener_trimestre_actual_info()
        estudiantes = self._matriculas.listar_estudiantes_activos_seccion(seccion_id)
        if datos.estudiante_idx >= len(estudiantes):
            raise ValidacionCnebError("El índice de estudiante no pertenece a la nómina activa.")
        est = estudiantes[datos.estudiante_idx]
        ahora = self._reloj()
        obs = self._repo.crear_observacion(
            estudianteId=est.estudiante_id,
            seccionId=seccion_id,
            trimestreId=trimestre.id,
            docenteId=personal_id,
            tipo="positiva" if datos.tipo == "Positiva" else "porMejorar",
            descripcion=datos.texto,
            estado="publicada",
            publicadaEn=ahora,
        )
        return ObservacionDocenteOut(
            id=str(obs.id),
            estudiante_idx=datos.estudiante_idx,
            tipo=datos.tipo,
            texto=obs.descripcion,
            fecha=_fecha_corta(ahora),
        )

    def listar_mensajes_docente(
        self, actor: UsuarioAutenticado, *, personal_id: uuid.UUID
    ) -> BandejaEnviadosDocenteOut:
        secciones = self._institucion.listar_secciones_de_docente_info(personal_id)
        secciones_out: list[SeccionDestinatariosOut] = []
        sec_nombre_por_id = {s.id: s.nombre for s in secciones}
        est_nombre_por_id: dict[uuid.UUID, str] = {}
        for sec in secciones:
            ests = self._matriculas.listar_estudiantes_activos_seccion(sec.id)
            for e in ests:
                est_nombre_por_id[e.estudiante_id] = e.nombre_completo
            secciones_out.append(
                SeccionDestinatariosOut(
                    seccion_id=str(sec.id),
                    nombre=sec.nombre,
                    estudiantes_total=len(ests),
                    estudiantes=[
                        DestinatarioEstudianteOut(indice=i, nombre=e.nombre_completo) for i, e in enumerate(ests)
                    ],
                )
            )

        enviados = self._repo.listar_mensajes_autor(actor.id)
        enviados_out = [
            MensajeEnviadoDocenteOut(
                id=str(m.id),
                tipo=_TIPO_MENSAJE_BD_A_DOC.get(m.tipo, "Aviso"),  # type: ignore[arg-type]
                seccion_id=str(m.seccionId),
                destinatario=est_nombre_por_id.get(m.estudianteId, "Estudiante")
                if m.estudianteId
                else f"Toda la sección {sec_nombre_por_id.get(m.seccionId, '')}".strip(),
                asunto=m.asunto,
                cuerpo=m.cuerpo,
                fecha=_fecha_corta(m.publicadoEn or m.creadoEn),
            )
            for m in enviados
        ]
        return BandejaEnviadosDocenteOut(secciones=secciones_out, enviados=enviados_out)

    def enviar_mensaje_docente(
        self, actor: UsuarioAutenticado, *, personal_id: uuid.UUID, datos: MensajeDocenteCreateIn
    ) -> MensajeEnviadoDocenteOut:
        try:
            sec_id = uuid.UUID(datos.seccion_id.strip())
        except ValueError as err:
            raise RecursoEvaluacionNoEncontradoError(f"Sección inválida '{datos.seccion_id}'.") from err

        info_sec = self._institucion.obtener_info_seccion(sec_id)
        estudiantes = self._matriculas.listar_estudiantes_activos_seccion(sec_id)
        estudiante_id = None
        destinatario = f"Toda la sección {info_sec.nombre}"
        if datos.estudiante_idx is not None:
            if datos.estudiante_idx >= len(estudiantes):
                raise ValidacionCnebError("El estudiante seleccionado no pertenece a la sección.")
            est = estudiantes[datos.estudiante_idx]
            estudiante_id = est.estudiante_id
            destinatario = est.nombre_completo

        ahora = self._reloj()
        msg = self._repo.crear_mensaje(
            seccionId=sec_id,
            autorId=actor.id,
            estudianteId=estudiante_id,
            tipo=_TIPO_MENSAJE_UI_A_BD[datos.tipo],
            asunto=datos.asunto,
            cuerpo=datos.cuerpo,
            estado="publicada",
            publicadoEn=ahora,
            creadoEn=ahora,
        )
        return MensajeEnviadoDocenteOut(
            id=str(msg.id),
            tipo=datos.tipo,
            seccion_id=str(sec_id),
            destinatario=destinatario,
            asunto=msg.asunto,
            cuerpo=msg.cuerpo,
            fecha=_fecha_corta(ahora),
        )

    # --- Concurrencia optimista, cierre trimestral/anual y situación final (Grupo 4) ------------

    def actualizar_resultado_optimista(
        self,
        actor: UsuarioAutenticado,
        *,
        resultado_id: uuid.UUID,
        datos: ActualizarResultadoIn,
        ip: str,
    ) -> ResultadoActividadOut:
        actual = self._repo.obtener_resultado(resultado_id)
        if actual is None:
            raise RecursoEvaluacionNoEncontradoError(f"No existe el resultado '{resultado_id}'.")
        act = self._repo.obtener_actividad(actual.actividadId)
        antes_ui = reglas.nivel_bd_a_ui(actual.nivel) if actual.nivel else "—"
        nivel_bd = reglas.nivel_ui_a_bd(datos.nivel)

        actualizado = self._repo.actualizar_resultado_optimista(
            resultado_id,
            datos.version,
            nivel=nivel_bd,
            comentario=datos.comentario.strip() or None,
            calificado_en=self._reloj(),
        )
        if actualizado is None:
            raise ConflictoVersionError(
                "El resultado fue modificado previamente por otro usuario. Recarga e intenta nuevamente."
            )

        if act is not None and act.estado == "publicada":
            self._auditar(
                actor,
                tipo="Calificativo",
                entidad=f"Resultado · {act.titulo}",
                antes=antes_ui,
                despues=datos.nivel,
                ip=ip,
                entidad_id=actualizado.id,
            )

        return ResultadoActividadOut(
            id=str(actualizado.id),
            actividad_id=str(actualizado.actividadId),
            estudiante_id=str(actualizado.estudianteId),
            estado=actualizado.estado,
            nivel=reglas.nivel_bd_a_ui(actualizado.nivel) if actualizado.nivel else None,  # type: ignore[arg-type]
            comentario=actualizado.comentario or "",
            version=int(actualizado.version),
        )

    def actualizar_nivel_optimista(
        self,
        actor: UsuarioAutenticado,
        *,
        personal_id: uuid.UUID | None,
        nivel_id: uuid.UUID,
        datos: ActualizarNivelTrimestreIn,
        ip: str,
    ) -> NivelTrimestreOut:
        actual = self._repo.obtener_nivel_trimestre(nivel_id)
        if actual is None:
            raise RecursoEvaluacionNoEncontradoError(f"No existe el nivel trimestral '{nivel_id}'.")
        info_sec = self._institucion.obtener_info_seccion(actual.seccionId)
        conclusion_validada = reglas.validar_conclusion_descriptiva(
            nivel_educativo=info_sec.nivel,
            nivel_actual=datos.nivel,
            conclusion=datos.conclusion,
        )
        antes_ui = reglas.nivel_bd_a_ui(actual.nivel) if actual.nivel else "—"
        estaba_publicado = actual.estado == "publicada"
        nivel_bd = reglas.nivel_ui_a_bd(datos.nivel)
        nuevo_estado = "publicada" if datos.publicar else "borrador"

        actualizado = self._repo.actualizar_nivel_optimista(
            nivel_id,
            datos.version,
            nivel=nivel_bd,
            conclusion=conclusion_validada or None,
            estado=nuevo_estado,
            confirmado_por_id=personal_id if datos.publicar else actual.confirmadoPorId,
            confirmado_en=self._reloj() if datos.publicar else actual.confirmadoEn,
        )
        if actualizado is None:
            raise ConflictoVersionError(
                "El nivel trimestral fue modificado previamente por otro usuario. Recarga e intenta nuevamente."
            )

        if estaba_publicado:
            self._auditar(
                actor,
                tipo="Nivel",
                entidad="Nivel trimestral",
                antes=antes_ui,
                despues=datos.nivel,
                ip=ip,
                entidad_id=actualizado.id,
            )

        return NivelTrimestreOut(
            id=str(actualizado.id),
            estudiante_id=str(actualizado.estudianteId),
            competencia_id=str(actualizado.competenciaId),
            trimestre_id=str(actualizado.trimestreId),
            nivel_sugerido=reglas.nivel_bd_a_ui(actualizado.nivelSugerido) if actualizado.nivelSugerido else None,  # type: ignore[arg-type]
            nivel=reglas.nivel_bd_a_ui(actualizado.nivel) if actualizado.nivel else None,  # type: ignore[arg-type]
            conclusion=actualizado.conclusionDescriptiva or "",
            estado=actualizado.estado,
            version=int(actualizado.version),
        )

    def cerrar_trimestre(
        self,
        actor: UsuarioAutenticado,
        *,
        trimestre_identificador: str | int,
        datos: CerrarTrimestreIn,
        ip: str,
        registrar_post_commit: Callable[[Callable[[], None]], None] | None = None,
    ) -> CierreTrimestreOut:
        """Orquesta el cierre trimestral y anual (`ADR-009`) con encolado post-commit (`ADR-003`)."""
        trimestre = self._institucion.obtener_trimestre_por_numero_o_id(trimestre_identificador)
        reglas.validar_permiso_etapa_trimestre(trimestre.estado, "cierre_trimestre")

        niveles_trim = self._repo.listar_niveles_trimestre(trimestre.id)
        if not niveles_trim:
            raise ValidacionCnebError("No existen competencias confirmadas para cerrar el trimestre.")
        pendientes = [n for n in niveles_trim if n.estado != "publicada" or not n.nivel]
        if pendientes:
            raise ValidacionCnebError(
                f"Existen {len(pendientes)} niveles de competencia sin confirmar; no se puede cerrar el trimestre."
            )

        secciones = self._institucion.listar_secciones_vigentes_info()
        sec_por_id = {s.id: s for s in secciones}
        for n in niveles_trim:
            info_sec = sec_por_id.get(n.seccionId)
            if info_sec is not None and n.nivel:
                reglas.validar_conclusion_descriptiva(
                    nivel_educativo=info_sec.nivel,
                    nivel_actual=reglas.nivel_bd_a_ui(n.nivel),
                    conclusion=n.conclusionDescriptiva,
                )

        situaciones_calculadas = 0
        if trimestre.numero == 3:
            transversales_ids = {c.id for c in self._institucion.listar_competencias_transversales_info()}
            todos_trimestres = self._institucion.listar_trimestres_vigentes_info()
            trim_ids = [t.id for t in todos_trimestres]
            ahora = self._reloj()
            for sec in secciones:
                estudiantes = self._matriculas.listar_estudiantes_activos_seccion(sec.id)
                for est in estudiantes:
                    niveles_est = [
                        n
                        for n in self._repo.listar_niveles_estudiante(est.estudiante_id, trim_ids)
                        if n.estado == "publicada" and n.nivel
                    ]
                    ultimo_por_comp: dict[uuid.UUID, str] = {}
                    for n in niveles_est:
                        ultimo_por_comp[n.competenciaId] = reglas.nivel_bd_a_ui(n.nivel)
                    evaluaciones = [
                        reglas.EvaluacionCompetenciaAnual(
                            competencia_id=cid,
                            nivel=niv,
                            es_transversal=cid in transversales_ids,
                        )
                        for cid, niv in ultimo_por_comp.items()
                    ]
                    curriculares = [e for e in evaluaciones if not e.es_transversal]
                    if not curriculares:
                        continue
                    codigo_bd = reglas.calcular_situacion_final_anual(
                        nivel_educativo=sec.nivel,
                        grado=sec.grado,
                        evaluaciones=evaluaciones,
                    )
                    self._repo.guardar_situacion_final(
                        estudiante_id=est.estudiante_id,
                        anio_lectivo_id=trimestre.anio_lectivo_id,
                        codigo=codigo_bd,
                        observacion="Calculada automáticamente al cierre anual (RVM 094-2020).",
                        es_manual=False,
                        decidida_por_id=None,
                        calculada_en=ahora,
                    )
                    situaciones_calculadas += 1

        version_esperada = datos.version if datos.version is not None else trimestre.version
        cerrado = self._institucion.marcar_trimestre_cerrado(actor, trimestre.id, version_esperada, ip=ip)

        cola = self._cola or obtener_cola_tareas()
        secciones_ids = [s.id for s in secciones]

        def _encolar_lotes() -> None:
            for sid in secciones_ids:
                cola.encolar_generacion_libretas(
                    trimestre_id=cerrado.id,
                    seccion_id=sid,
                    clave_idempotencia=f"libreta-lote:{cerrado.id}:{sid}",
                )

        if registrar_post_commit is not None:
            registrar_post_commit(_encolar_lotes)
        else:
            _encolar_lotes()

        return CierreTrimestreOut(
            trimestre_id=str(cerrado.id),
            trimestre_numero=cerrado.numero,
            estado="Cerrado",
            version=cerrado.version,
            secciones_encoladas=len(secciones_ids),
            situaciones_calculadas=situaciones_calculadas,
        )

    def registrar_situacion_final_manual(
        self,
        actor: UsuarioAutenticado,
        *,
        estudiante_id: uuid.UUID,
        datos: SituacionFinalManualIn,
        ip: str,
    ) -> SituacionFinalOut:
        """Registra una decisión manual excepcional de situación final con sustento auditado (RF28, RF18)."""
        codigo_bd, sustento = reglas.validar_situacion_final_manual(datos.codigo, datos.sustento)
        anio = self._institucion.obtener_anio_vigente()
        previa = self._repo.obtener_situacion_final(estudiante_id, anio.id)
        antes_ui = reglas.situacion_bd_a_ui(previa.codigo) if previa else "—"

        guardada = self._repo.guardar_situacion_final(
            estudiante_id=estudiante_id,
            anio_lectivo_id=anio.id,
            codigo=codigo_bd,
            observacion=sustento,
            es_manual=True,
            decidida_por_id=actor.id,
            calculada_en=self._reloj(),
        )
        self._auditar(
            actor,
            tipo="Estado",
            entidad=f"Situación final · {anio.anio}",
            antes=antes_ui,
            despues=f"{datos.codigo} (manual)",
            ip=ip,
            entidad_id=guardada.id,
        )
        return SituacionFinalOut(
            id=str(guardada.id),
            estudiante_id=str(guardada.estudianteId),
            anio_lectivo_id=str(guardada.anioLectivoId),
            codigo=reglas.situacion_bd_a_ui(guardada.codigo),  # type: ignore[arg-type]
            observacion=guardada.observacion or "",
            es_manual=bool(guardada.esManual),
        )

    # --- Consultas de lectura consumidas por reportes y seguimiento (ADR-008) -------------------

    def listar_niveles_confirmados_seccion(
        self, seccion_id: uuid.UUID, trimestre_id: uuid.UUID
    ) -> list[dict[str, Any]]:
        """Devuelve los niveles confirmados de una sección y trimestre para exportación/libretas."""
        niveles = self._repo.listar_niveles_seccion_trimestre(seccion_id, trimestre_id)
        return [
            {
                "estudiante_id": n.estudianteId,
                "competencia_id": n.competenciaId,
                "nivel": reglas.nivel_bd_a_ui(n.nivel) if n.nivel else None,
                "conclusion": n.conclusionDescriptiva or "",
                "confirmado": n.estado == "publicada" and bool(n.nivel),
            }
            for n in niveles
        ]

    def obtener_situacion_final_estudiante(
        self, estudiante_id: uuid.UUID, anio_lectivo_id: uuid.UUID
    ) -> str | None:
        """Devuelve la sigla oficial (`PRO`, `PER`, `RR`) de la situación final anual si ya fue calculada."""
        sf = self._repo.obtener_situacion_final(estudiante_id, anio_lectivo_id)
        if sf is None:
            return None
        return reglas.situacion_bd_a_ui(sf.codigo)

    def resumen_avance_seccion(self, seccion_id: uuid.UUID, trimestre_id: uuid.UUID) -> dict[str, int]:
        """Devuelve métricas agregadas de evaluación de una sección sin caché (RF31, ADR-006)."""
        actividades = self._repo.listar_actividades_seccion(seccion_id, trimestre_id)
        publicadas = [a for a in actividades if a.estado == "publicada"]
        niveles = self._repo.listar_niveles_seccion_trimestre(seccion_id, trimestre_id)
        confirmados = [n for n in niveles if n.estado == "publicada" and bool(n.nivel)]
        competencias_confirmadas = len({n.competenciaId for n in confirmados})
        observaciones = self._repo.listar_observaciones_seccion(seccion_id, trimestre_id)
        return {
            "actividades_publicadas": len(publicadas),
            "niveles_confirmados": len(confirmados),
            "competencias_confirmadas": competencias_confirmadas,
            "observaciones_total": len(observaciones),
        }

    # --- Internos -------------------------------------------------------------------------------

    @staticmethod
    def _resolver_competencia(asig: Any, codigo: CodigoCompetencia) -> Any:
        indice = ("C1", "C2", "C3", "C4").index(codigo)
        if indice < len(asig.competencias):
            return asig.competencias[indice]
        if asig.competencias:
            return asig.competencias[0]
        raise RecursoEvaluacionNoEncontradoError(f"La asignatura '{asig.nombre}' no tiene competencias registradas.")

    def _resolver_nombre_actor(self, actor: UsuarioAutenticado) -> str:
        if self._nombre_actor_fn is not None:
            return self._nombre_actor_fn(actor)
        directorio = self._directorio_inyectado or obtener_directorio()
        try:
            perfil = directorio.perfil_de_usuario(self._sesion, actor.id)  # type: ignore[arg-type]
        except RuntimeError:
            perfil = None
        if perfil is not None:
            nombre = f"{perfil.nombres} {perfil.apellidos}".strip()
            if nombre:
                return nombre
        return actor.documento

    def _auditar(
        self,
        actor: UsuarioAutenticado,
        *,
        tipo: str,
        entidad: str,
        antes: str | None,
        despues: str | None,
        ip: str,
        entidad_id: uuid.UUID | None = None,
    ) -> None:
        self._auditoria.registrar(
            tipo=tipo,
            entidad=entidad,
            antes=antes,
            despues=despues,
            usuario=self._resolver_nombre_actor(actor),
            rol=etiqueta_rol(actor.rol),
            ip=ip,
            usuario_id=actor.id,
            entidad_id=entidad_id,
        )
