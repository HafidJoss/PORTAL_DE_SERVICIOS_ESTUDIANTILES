"""Capa de negocio del módulo de asistencia (RF19, RF20, RF18, ADR-005, ADR-008).

No importa FastAPI ni hace commit: la petición confirma la transacción (Unit of Work).
"""

import uuid
from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Any, Protocol

from app.core.directorio import DirectorioPersonas, obtener_directorio
from app.core.ocupacion import ContextoEscolar, obtener_contexto_escolar
from app.core.roles import etiqueta_rol
from app.modules.identidad.service import UsuarioAutenticado

from . import reglas
from .exceptions import (
    EstudianteFueraDeNominaError,
    IncidenciaNoEncontradaError,
    IncidenciaNoJustificableError,
    JustificacionNoEncontradaError,
)
from .schemas import (
    AsistenciaDiariaSeccionOut,
    AsistenciaMesOut,
    DiaAsistenciaOut,
    FilaAsistenciaDiariaOut,
    IncidenciaAsistenciaOut,
    JustificacionAuxiliarOut,
    JustificacionCreateIn,
    JustificacionOut,
    KpisAsistenciaOut,
    ListaJustificacionesSeccionOut,
    RegistroDiarioMasivoIn,
    ResolverJustificacionIn,
)


class RepositorioAsistencia(Protocol):
    def listar_mes_estudiante(self, estudiante_id: uuid.UUID, anio: int, mes: int) -> list[Any]: ...
    def listar_justificaciones_por_registros(self, registro_ids: list[uuid.UUID]) -> list[Any]: ...
    def obtener_registro(self, registro_id: uuid.UUID) -> Any | None: ...
    def obtener_justificacion_por_registro(self, registro_id: uuid.UUID) -> Any | None: ...
    def crear_justificacion(
        self,
        *,
        registro_id: uuid.UUID,
        estudiante_id: uuid.UUID,
        solicitante_id: uuid.UUID,
        motivo: str,
    ) -> Any: ...
    def listar_seccion_fecha(self, seccion_id: uuid.UUID, fecha: date) -> list[Any]: ...
    def guardar_registro_diario(
        self,
        *,
        estudiante_id: uuid.UUID,
        seccion_id: uuid.UUID,
        fecha: date,
        codigo: str,
        registrado_por_id: uuid.UUID,
        observacion: str | None,
    ) -> Any: ...
    def listar_justificaciones_seccion(self, seccion_id: uuid.UUID) -> list[tuple[Any, Any]]: ...
    def obtener_justificacion_con_registro(self, justificacion_id: uuid.UUID) -> tuple[Any, Any] | None: ...
    def actualizar_resolucion_justificacion(
        self,
        *,
        justificacion_id: uuid.UUID,
        nuevo_estado: str,
        nuevo_codigo_registro: str,
        respuesta: str,
        resuelta_por_id: uuid.UUID,
        resuelta_en: datetime,
    ) -> tuple[Any, Any]: ...


class _AuditoriaAsistencia(Protocol):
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


class ServicioAsistencia:
    """Casos de uso de asistencia mensual, justificaciones y toma diaria del Auxiliar."""

    def __init__(
        self,
        repositorio: RepositorioAsistencia,
        *,
        institucion: Any,
        matriculas: Any,
        auditoria: _AuditoriaAsistencia,
        sesion: Any = None,
        directorio: DirectorioPersonas | None = None,
        contexto_escolar: ContextoEscolar | None = None,
        nombre_actor: Callable[[UsuarioAutenticado], str] | None = None,
        reloj: Callable[[], datetime] | None = None,
    ) -> None:
        self._repo = repositorio
        self._institucion = institucion
        self._matriculas = matriculas
        self._auditoria = auditoria
        self._sesion = sesion
        self._directorio_inyectado = directorio
        self._contexto_inyectado = contexto_escolar
        self._nombre_actor_fn = nombre_actor
        self._reloj = reloj or (lambda: datetime.now(UTC))

    # --- Consulta mensual y envío de justificación (Estudiante / Apoderado, RF20) ---------------

    def obtener_asistencia_mensual(self, estudiante_id: uuid.UUID, *, mes: int, anio: int) -> AsistenciaMesOut:
        """Devuelve KPIs, calendario del mes e incidencias del estudiante desde PostgreSQL."""
        registros = self._repo.listar_mes_estudiante(estudiante_id, anio, mes)
        justificaciones = (
            self._repo.listar_justificaciones_por_registros([r.id for r in registros]) if registros else []
        )
        just_por_reg = {j.registroAsistenciaId: j for j in justificaciones}

        ctx = self._contexto().contexto_estudiantes(self._sesion, [estudiante_id]).get(estudiante_id)
        seccion = ctx.grado_seccion if ctx else ""

        seccion_ids = list({r.seccionId for r in registros if getattr(r, "seccionId", None) is not None})
        tiene_lote = (
            self._institucion is not None
            and hasattr(self._institucion, "obtener_info_secciones_por_ids")
        )
        secciones_por_id = (
            self._institucion.obtener_info_secciones_por_ids(seccion_ids)
            if seccion_ids and tiene_lote
            else {}
        )

        kpis_dict = reglas.calcular_kpis_mensuales([r.codigo for r in registros])
        dias = [
            DiaAsistenciaOut(
                dia=r.fecha.day,
                codigo=reglas.codigo_bd_a_ui(r.codigo),  # type: ignore[arg-type]
                nombre_estado=reglas.etiqueta_codigo_asistencia(reglas.codigo_bd_a_ui(r.codigo)),
                seccion=(
                    secciones_por_id[r.seccionId].nombre
                    if getattr(r, "seccionId", None) in secciones_por_id
                    else seccion
                ),
            )
            for r in registros
        ]

        incidencias: list[IncidenciaAsistenciaOut] = []
        for r in registros:
            codigo_ui = reglas.codigo_bd_a_ui(r.codigo)
            if codigo_ui == "P":
                continue
            just = just_por_reg.get(r.id)
            tiene_just = just is not None
            detalle = (r.observacion or "").strip()
            if not detalle and just is not None:
                detalle = just.motivo
            if not detalle:
                detalle = reglas.etiqueta_codigo_asistencia(codigo_ui)
            seccion_reg = (
                secciones_por_id[r.seccionId].nombre
                if getattr(r, "seccionId", None) in secciones_por_id
                else seccion
            )
            incidencias.append(
                IncidenciaAsistenciaOut(
                    id=str(r.id),
                    fecha=reglas.formatear_fecha_incidencia(r.fecha),
                    codigo=codigo_ui,  # type: ignore[arg-type]
                    nombre_estado=reglas.etiqueta_codigo_asistencia(codigo_ui),
                    detalle=detalle,
                    seccion=seccion_reg,
                    puede_justificar=reglas.puede_justificarse(r.codigo, tiene_justificacion=tiene_just),
                    justificacion_enviada=tiene_just or codigo_ui in {"FJ", "TJ"},
                )
            )

        return AsistenciaMesOut(
            estudiante_id=str(estudiante_id),
            mes=mes,
            anio=anio,
            seccion=seccion,
            kpis=KpisAsistenciaOut(
                porcentaje=str(kpis_dict["porcentaje"]),
                presentes=int(kpis_dict["presentes"]),
                tardanzas=int(kpis_dict["tardanzas"]),
                faltas=int(kpis_dict["faltas"]),
                justificadas=int(kpis_dict["justificadas"]),
            ),
            dias=dias,
            incidencias=incidencias,
        )

    def enviar_justificacion(
        self,
        actor: UsuarioAutenticado,
        *,
        estudiante_id: uuid.UUID,
        datos: JustificacionCreateIn,
    ) -> JustificacionOut:
        """Registra una justificación escrita del apoderado sobre una falta o tardanza (RF20)."""
        registro_id = self._parsear_uuid(datos.incidencia_id, error_tipo="incidencia")
        registro = self._repo.obtener_registro(registro_id)
        if registro is None or registro.estudianteId != estudiante_id:
            raise IncidenciaNoEncontradaError(
                f"No existe la incidencia '{datos.incidencia_id}' para este estudiante."
            )

        existente = self._repo.obtener_justificacion_por_registro(registro.id)
        if not reglas.puede_justificarse(registro.codigo, tiene_justificacion=existente is not None):
            raise IncidenciaNoJustificableError(
                "Esta incidencia ya cuenta con justificación o no requiere envío."
            )

        motivo_limpio = datos.motivo.strip()
        detalle_limpio = datos.detalle.strip()
        motivo_completo = f"{motivo_limpio}: {detalle_limpio}"
        creada = self._repo.crear_justificacion(
            registro_id=registro.id,
            estudiante_id=estudiante_id,
            solicitante_id=actor.id,
            motivo=motivo_completo,
        )
        return JustificacionOut(
            id=str(creada.id),
            incidencia_id=str(registro.id),
            estudiante_id=str(estudiante_id),
            estado=reglas.estado_justificacion_bd_a_ui(creada.estado),  # type: ignore[arg-type]
            motivo=motivo_limpio,
            detalle=detalle_limpio,
            mensaje="Justificación enviada al auxiliar de educación.",
        )

    # --- Flujo del Auxiliar: toma diaria y resolución de justificaciones (RF19, RF18) -----------

    def consultar_asistencia_diaria(self, *, seccion_id: uuid.UUID, fecha: date) -> AsistenciaDiariaSeccionOut:
        """Devuelve la nómina activa de la sección y el estado de asistencia en una fecha."""
        info_seccion = self._institucion.obtener_info_seccion(seccion_id)
        estudiantes = self._matriculas.listar_estudiantes_activos_seccion(seccion_id)
        registros = self._repo.listar_seccion_fecha(seccion_id, fecha)
        reg_por_est = {r.estudianteId: r for r in registros}
        justs = self._repo.listar_justificaciones_por_registros([r.id for r in registros]) if registros else []
        pendientes_por_reg = {j.registroAsistenciaId for j in justs if j.estado == "enRevision"}

        filas: list[FilaAsistenciaDiariaOut] = []
        registrados = 0
        for est in estudiantes:
            reg = reg_por_est.get(est.estudiante_id)
            if reg is not None:
                registrados += 1
                codigo_ui = reglas.codigo_bd_a_ui(reg.codigo)
                nombre_estado = reglas.etiqueta_codigo_asistencia(codigo_ui)
                observacion = reg.observacion
                just_pendiente = reg.id in pendientes_por_reg
            else:
                codigo_ui = ""
                nombre_estado = "Sin registrar"
                observacion = None
                just_pendiente = False

            filas.append(
                FilaAsistenciaDiariaOut(
                    estudiante_id=str(est.estudiante_id),
                    nombre=est.nombre_completo,
                    codigo_siagie=est.codigo_siagie,
                    codigo=codigo_ui,  # type: ignore[arg-type]
                    nombre_estado=nombre_estado,
                    observacion=observacion,
                    justificacion_pendiente=just_pendiente,
                )
            )

        return AsistenciaDiariaSeccionOut(
            seccion_id=str(seccion_id),
            seccion_nombre=info_seccion.nombre,
            fecha=fecha,
            total_estudiantes=len(estudiantes),
            registrados=registrados,
            filas=filas,
        )

    def registrar_asistencia_diaria(
        self,
        *,
        seccion_id: uuid.UUID,
        personal_id: uuid.UUID,
        datos: RegistroDiarioMasivoIn,
    ) -> AsistenciaDiariaSeccionOut:
        """Valida toda la carga masiva antes de escribir y persiste de forma idempotente (RF19)."""
        estudiantes = self._matriculas.listar_estudiantes_activos_seccion(seccion_id)
        activos_ids = {est.estudiante_id for est in estudiantes}

        validados: list[tuple[uuid.UUID, str, str | None]] = []
        for item in datos.registros:
            try:
                est_id = uuid.UUID(item.estudiante_id.strip())
            except ValueError as err:
                raise EstudianteFueraDeNominaError(
                    f"El estudiante '{item.estudiante_id}' no pertenece a la nómina activa de la sección."
                ) from err
            if est_id not in activos_ids:
                raise EstudianteFueraDeNominaError(
                    f"El estudiante '{item.estudiante_id}' no pertenece a la nómina activa de la sección."
                )
            codigo_bd = reglas.codigo_ui_a_bd(item.codigo)
            obs = item.observacion.strip() if item.observacion else None
            validados.append((est_id, codigo_bd, obs or None))

        for est_id, codigo_bd, obs in validados:
            self._repo.guardar_registro_diario(
                estudiante_id=est_id,
                seccion_id=seccion_id,
                fecha=datos.fecha,
                codigo=codigo_bd,
                registrado_por_id=personal_id,
                observacion=obs,
            )

        return self.consultar_asistencia_diaria(seccion_id=seccion_id, fecha=datos.fecha)

    def listar_justificaciones_seccion(self, *, seccion_id: uuid.UUID) -> ListaJustificacionesSeccionOut:
        """Lista las justificaciones de una sección con las pendientes al inicio."""
        estudiantes = {
            e.estudiante_id: e.nombre_completo for e in self._matriculas.listar_estudiantes_activos_seccion(seccion_id)
        }
        pares = self._repo.listar_justificaciones_seccion(seccion_id)
        pares.sort(key=lambda par: (0 if par[0].estado == "enRevision" else 1, par[1].fecha), reverse=False)
        salida = [self._serializar_justificacion_auxiliar(j, r, estudiantes) for j, r in pares]
        pendientes = sum(1 for item in salida if item.estado == "en_revision")
        return ListaJustificacionesSeccionOut(
            seccion_id=str(seccion_id),
            pendientes=pendientes,
            justificaciones=salida,
        )

    def resolver_justificacion(
        self,
        actor: UsuarioAutenticado,
        *,
        seccion_id: uuid.UUID,
        justificacion_id: uuid.UUID,
        datos: ResolverJustificacionIn,
        ip: str,
    ) -> JustificacionAuxiliarOut:
        """Aprueba o rechaza una justificación de la sección y registra auditoría atómica (RF18, RF19)."""
        par = self._repo.obtener_justificacion_con_registro(justificacion_id)
        if par is None or par[1].seccionId != seccion_id:
            raise JustificacionNoEncontradaError(
                f"No existe la justificación '{justificacion_id}' en la sección indicada."
            )
        just, reg = par
        estado_anterior_ui = reglas.estado_justificacion_bd_a_ui(just.estado)
        codigo_anterior_ui = reglas.codigo_bd_a_ui(reg.codigo)

        nuevo_estado_bd, nuevo_codigo_bd, respuesta_limpia = reglas.validar_resolucion_justificacion(
            estado_actual=just.estado,
            codigo_registro_actual=reg.codigo,
            accion=datos.accion,
            respuesta=datos.respuesta,
        )

        just_act, reg_act = self._repo.actualizar_resolucion_justificacion(
            justificacion_id=just.id,
            nuevo_estado=nuevo_estado_bd,
            nuevo_codigo_registro=nuevo_codigo_bd,
            respuesta=respuesta_limpia,
            resuelta_por_id=actor.id,
            resuelta_en=self._reloj(),
        )

        nuevo_estado_ui = reglas.estado_justificacion_bd_a_ui(just_act.estado)
        nuevo_codigo_ui = reglas.codigo_bd_a_ui(reg_act.codigo)
        self._auditoria.registrar(
            tipo="Estado",
            entidad=f"Justificación asistencia · {reg_act.fecha.isoformat()}",
            antes=f"{codigo_anterior_ui} ({estado_anterior_ui})",
            despues=f"{nuevo_codigo_ui} ({nuevo_estado_ui})",
            usuario=self._resolver_nombre_actor(actor),
            rol=etiqueta_rol(actor.rol),
            ip=ip,
            usuario_id=actor.id,
            entidad_id=just_act.id,
        )

        estudiantes = {
            e.estudiante_id: e.nombre_completo for e in self._matriculas.listar_estudiantes_activos_seccion(seccion_id)
        }
        return self._serializar_justificacion_auxiliar(just_act, reg_act, estudiantes)

    # --- Internos -------------------------------------------------------------------------------

    def _contexto(self) -> ContextoEscolar:
        return self._contexto_inyectado or obtener_contexto_escolar()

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

    @staticmethod
    def _parsear_uuid(valor: str, *, error_tipo: str) -> uuid.UUID:
        try:
            return uuid.UUID(valor.strip())
        except ValueError as err:
            if error_tipo == "incidencia":
                raise IncidenciaNoEncontradaError(f"No existe la incidencia '{valor}'.") from err
            raise JustificacionNoEncontradaError(f"No existe la justificación '{valor}'.") from err

    @staticmethod
    def _serializar_justificacion_auxiliar(
        just: Any,
        reg: Any,
        nombres_estudiantes: dict[uuid.UUID, str],
    ) -> JustificacionAuxiliarOut:
        return JustificacionAuxiliarOut(
            id=str(just.id),
            incidencia_id=str(reg.id),
            estudiante_id=str(just.estudianteId),
            estudiante_nombre=nombres_estudiantes.get(just.estudianteId, str(just.estudianteId)),
            fecha=reglas.formatear_fecha_incidencia(reg.fecha),
            codigo_asistencia=reglas.codigo_bd_a_ui(reg.codigo),  # type: ignore[arg-type]
            motivo=just.motivo,
            estado=reglas.estado_justificacion_bd_a_ui(just.estado),  # type: ignore[arg-type]
            respuesta=just.respuesta,
        )
