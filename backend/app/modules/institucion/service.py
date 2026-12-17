"""Capa de negocio del módulo de institución: tablero, trimestres y catálogo escolar.

Requisitos: RF03–RF05, RF18, RF27, RF30, RF31.
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any, Protocol
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.core.directorio import DirectorioPersonas, PersonalActivo, obtener_directorio
from app.core.ocupacion import OcupacionSecciones, obtener_ocupacion
from app.core.roles import etiqueta_rol
from app.modules.auditoria.service import ServicioAuditoria
from app.modules.identidad.service import UsuarioAutenticado

from . import reglas
from .exceptions import (
    AnioLectivoDuplicadoError,
    ConflictoVersionTrimestreError,
    DatosCatalogoInvalidosError,
    PermisoInstitucionDenegadoError,
    RecursoInstitucionNoEncontradoError,
    SinAnioLectivoVigenteError,
)
from .schemas import (
    AnioLectivoCreateIn,
    AsignacionDocenteOut,
    AsignacionDocenteUpdateIn,
    AsignaturaCatalogoOut,
    AvanceSeccionOut,
    CatalogoAsignaturasOut,
    CompetenciaAreaCnebOut,
    EliminacionSeccionOut,
    EstadoAsignaturaIn,
    FechasTrimestreIn,
    KpisTableroAdminOut,
    ListaAsignacionesOut,
    ListaSeccionesOut,
    ListaTrimestresOut,
    NivelAsignaturas,
    NivelCatalogo,
    PersonalDisponibleOut,
    ResumenCuentasAdminOut,
    SeccionAdminOut,
    SeccionCreateIn,
    SeccionUpdateIn,
    SolicitudAdminOut,
    TableroAdminOut,
    TipoSolicitudAdmin,
    TransicionTrimestreIn,
    TrimestreAdminOut,
)

_ZONA_LIMA = ZoneInfo("America/Lima")

_MESES_LARGOS = (
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
)
_MESES_CORTOS = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")
_DIAS_SEMANA = ("Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo")

_NOMBRE_CORTO_TRIMESTRE: dict[int, str] = {1: "I", 2: "II", 3: "III"}
_TIPO_SOLICITUD_BD_A_UI: dict[str, TipoSolicitudAdmin] = {
    "cuenta": "Cuenta",
    "asignacion": "Asignación",
    "reapertura": "Reapertura",
    "catalogo": "Catálogo",
}
_ETIQUETA_ACCION_SOLICITUD: dict[str, str] = {
    "cuenta": "Ir a la cuenta",
    "asignacion": "Ir a asignaciones",
    "reapertura": "Ir a trimestres",
    "catalogo": "Ir a secciones",
}
_RUTA_DEFECTO_SOLICITUD: dict[str, str] = {
    "cuenta": "/cuentas",
    "asignacion": "/catalogo",
    "reapertura": "/trimestres",
    "catalogo": "/catalogo",
}


@dataclass(frozen=True)
class InfoSeccion:
    """Resumen público de una sección consumido por otros módulos (ADR-008)."""

    id: uuid.UUID
    anio_lectivo_id: uuid.UUID
    nivel: str
    grado: int
    letra: str
    nombre: str
    tutor_id: uuid.UUID | None
    tutor_nombre: str


@dataclass(frozen=True)
class InfoTrimestre:
    """Resumen público de un trimestre consumido por evaluación y reportes (ADR-008)."""

    id: uuid.UUID
    anio_lectivo_id: uuid.UUID
    numero: int
    nombre: str
    estado: str
    libreta_publicada: bool
    version: int


@dataclass(frozen=True)
class InfoCompetenciaCneb:
    """Competencia CNEB con sus capacidades y marca de transversalidad."""

    id: uuid.UUID
    asignatura_id: uuid.UUID | None
    codigo: str
    nombre: str
    es_transversal: bool
    capacidades: tuple[tuple[uuid.UUID, str], ...]


@dataclass(frozen=True)
class InfoAsignaturaCneb:
    """Asignatura CNEB con sus competencias y capacidades."""

    id: uuid.UUID
    nombre: str
    nivel: str
    competencias: tuple[InfoCompetenciaCneb, ...]


class RepositorioInstitucion(Protocol):
    """Puerto de persistencia para el módulo de institución."""

    def obtener_anio_vigente(self) -> Any | None: ...

    def listar_anios_lectivos(self) -> list[int]: ...

    def desmarcar_anio_vigente(self) -> None: ...

    def crear_anio_lectivo(self, *, anio: int, fecha_inicio: date, fecha_fin: date) -> Any | None: ...

    def crear_trimestres(self, anio_lectivo_id: uuid.UUID, trimestres: list[dict[str, Any]]) -> list[Any]: ...

    def actualizar_fechas_anio(self, anio_lectivo_id: uuid.UUID, **campos: Any) -> None: ...

    def listar_trimestres(self, anio_lectivo_id: uuid.UUID) -> list[Any]: ...

    def obtener_trimestre_por_numero(self, anio_lectivo_id: uuid.UUID, numero: int) -> Any | None: ...

    def actualizar_trimestre_optimista(
        self,
        trimestre_id: uuid.UUID,
        version_esperada: int,
        **campos: Any,
    ) -> Any | None: ...

    def listar_solicitudes(self) -> list[Any]: ...

    def obtener_solicitud(self, solicitud_id: uuid.UUID) -> Any | None: ...

    def marcar_solicitud_atendida(
        self,
        solicitud_id: uuid.UUID,
        *,
        atendida_por_id: uuid.UUID,
        atendida_en: datetime,
    ) -> Any | None: ...

    def listar_secciones(
        self,
        anio_lectivo_id: uuid.UUID,
        *,
        nivel: str | None = None,
        grado: int | None = None,
    ) -> list[Any]: ...

    def obtener_seccion(self, seccion_id: uuid.UUID) -> Any | None: ...

    def obtener_secciones_por_ids(self, seccion_ids: list[uuid.UUID]) -> list[Any]: ...

    def crear_seccion(
        self,
        *,
        anio_lectivo_id: uuid.UUID,
        nivel: str,
        grado: int,
        letra: str,
        tutor_id: uuid.UUID | None,
        auxiliar_id: uuid.UUID | None,
    ) -> Any: ...

    def actualizar_seccion(self, seccion_id: uuid.UUID, **campos: Any) -> Any | None: ...

    def eliminar_asignaciones_de_seccion(self, seccion_id: uuid.UUID) -> int: ...

    def eliminar_seccion(self, seccion_id: uuid.UUID) -> bool: ...

    def listar_asignaturas(self, *, nivel: str | None = None, solo_activas: bool = False) -> list[Any]: ...

    def actualizar_asignatura(self, asignatura_id: uuid.UUID, **campos: Any) -> Any | None: ...

    def listar_secciones_con_asignacion(self, anio_lectivo_id: uuid.UUID, asignatura_id: uuid.UUID) -> list[Any]: ...

    def obtener_asignatura_por_nombre_y_nivel(self, nombre: str, nivel: str) -> Any | None: ...

    def obtener_asignatura_por_id(self, asignatura_id: uuid.UUID) -> Any | None: ...

    def listar_competencias(
        self,
        *,
        asignatura_ids: list[uuid.UUID] | None = None,
        solo_transversales: bool = False,
    ) -> list[Any]: ...

    def listar_capacidades(self, competencia_ids: list[uuid.UUID]) -> list[Any]: ...

    def listar_asignaciones_seccion(self, seccion_id: uuid.UUID) -> list[Any]: ...

    def obtener_asignacion(self, seccion_id: uuid.UUID, asignatura_id: uuid.UUID) -> Any | None: ...

    def guardar_asignacion(
        self,
        *,
        seccion_id: uuid.UUID,
        asignatura_id: uuid.UUID,
        titular_id: uuid.UUID | None,
        suplente_id: uuid.UUID | None,
    ) -> Any: ...

    def secciones_de_personal(self, anio_lectivo_id: uuid.UUID, personal_id: uuid.UUID) -> list[Any]: ...


def _etiqueta_estado_area(activa: bool) -> str:
    return "Activa" if activa else "Inactiva"


def _formatear_fecha_larga(fecha: date) -> str:
    return f"{fecha.day} de {_MESES_LARGOS[fecha.month - 1]}"


def _formatear_fechas_trimestre(trimestre: Any) -> str:
    inicio: date = trimestre.fechaInicio
    fin: date = trimestre.fechaFin
    base = f"{_formatear_fecha_larga(inicio)} – {_formatear_fecha_larga(fin)} de {fin.year}"
    if trimestre.libretaPublicada and trimestre.libretaPublicadaEn is not None:
        con_zona = (
            trimestre.libretaPublicadaEn.replace(tzinfo=UTC)
            if trimestre.libretaPublicadaEn.tzinfo is None
            else trimestre.libretaPublicadaEn
        )
        local = con_zona.astimezone(_ZONA_LIMA)
        return f"{base} · libreta publicada el {local.day} {_MESES_CORTOS[local.month - 1]}"
    return base


def _formatear_fecha_solicitud(creado_en: datetime | None) -> str:
    if creado_en is None:
        return "Hoy"
    con_zona = creado_en.replace(tzinfo=UTC) if creado_en.tzinfo is None else creado_en
    local = con_zona.astimezone(_ZONA_LIMA)
    return f"{local.day} {_MESES_CORTOS[local.month - 1]}, {local.strftime('%H:%M')}"


def _etiqueta_auxiliar_seccion(
    nivel_ui: str,
    tutor_id: uuid.UUID | None,
    auxiliar_id: uuid.UUID | None,
    nombres: dict[uuid.UUID, str],
) -> str:
    if auxiliar_id is not None:
        return nombres.get(auxiliar_id, "Sin asignar")
    if nivel_ui == "Primaria" and tutor_id is not None:
        return "Tutor(a) de la sección"
    return "Sin asignar"


class ServicioInstitucion:
    """Casos de uso de institución, trimestres, catálogo CNEB y consultas para matrículas."""

    def __init__(
        self,
        repositorio: RepositorioInstitucion,
        *,
        sesion: Session | None = None,
        auditoria: ServicioAuditoria | None = None,
        directorio: DirectorioPersonas | None = None,
        ocupacion: OcupacionSecciones | None = None,
        reloj: Callable[[], datetime] | None = None,
    ) -> None:
        self._repo = repositorio
        self._sesion = sesion
        self._auditoria = auditoria
        self._directorio_inyectado = directorio
        self._ocupacion_inyectada = ocupacion
        self._reloj = reloj or (lambda: datetime.now(UTC))

    # --- Tablero y solicitudes (RF31) -----------------------------------------------------------

    def obtener_tablero_admin(self, actor: UsuarioAutenticado) -> TableroAdminOut:
        """Devuelve el tablero operativo del Administrador con datos reales."""
        anio = self.obtener_anio_vigente()
        trimestres = self._listar_trimestres_o_error(anio.id)
        actual = self._trimestre_vigente(trimestres)
        secciones = self._repo.listar_secciones(anio.id)

        estado_actual_ui = reglas.estado_bd_a_trimestre(actual.estado)
        # Mientras el módulo evaluacion no migre a PostgreSQL, el avance refleja el cierre real del trimestre.
        porcentaje_avance = 100 if estado_actual_ui == "Cerrado" else 0
        avance_secciones = [
            AvanceSeccionOut(seccion=f"{sec.grado}.° {sec.letra}", porcentaje=porcentaje_avance)
            for sec in secciones
        ]
        completas = sum(1 for item in avance_secciones if item.porcentaje == 100)
        pendientes_cierre = len(avance_secciones) - completas

        solicitudes_bd = self._repo.listar_solicitudes()
        solicitudes = [self._serializar_solicitud(sol) for sol in solicitudes_bd]
        solicitudes_pendientes = sum(1 for sol in solicitudes_bd if not sol.atendida)

        resumen_dir = self._directorio().resumen_estados_cuentas(self._sesion)  # type: ignore[arg-type]
        ahora_local = self._reloj().astimezone(_ZONA_LIMA)
        fecha_texto = (
            f"{_DIAS_SEMANA[ahora_local.weekday()]} {ahora_local.day} de "
            f"{_MESES_LARGOS[ahora_local.month - 1]} · Año escolar {anio.anio}"
        )
        saludo = f"Buenos días, {self._nombre_actor(actor)}"
        trimestre_out = self._serializar_trimestre(actual, pendientes_cierre)

        return TableroAdminOut(
            anio_lectivo=anio.anio,
            fecha_actual_texto=fecha_texto,
            saludo=saludo,
            periodo_texto=f"{trimestre_out.nombre} · {trimestre_out.estado}",
            kpis=KpisTableroAdminOut(
                solicitudes_pendientes=solicitudes_pendientes,
                cuentas_sin_activar=resumen_dir.pendientes,
                secciones_con_cierre=completas,
                total_secciones_seguimiento=len(avance_secciones),
            ),
            solicitudes=solicitudes,
            trimestre_actual=trimestre_out,
            avance_secciones=avance_secciones,
            resumen_cuentas=ResumenCuentasAdminOut(
                activas=resumen_dir.activas,
                pendientes=resumen_dir.pendientes,
                bloqueadas=resumen_dir.bloqueadas,
            ),
        )

    def atender_solicitud(
        self,
        actor: UsuarioAutenticado,
        solicitud_id: uuid.UUID,
        *,
        ip: str,
    ) -> SolicitudAdminOut:
        """Marca una solicitud operativa como atendida y registra el cambio en auditoría."""
        solicitud = self._repo.obtener_solicitud(solicitud_id)
        if solicitud is None:
            raise RecursoInstitucionNoEncontradoError(
                f"No existe una solicitud operativa con identificador '{solicitud_id}'."
            )
        ya_atendida = bool(solicitud.atendida)
        actualizada = self._repo.marcar_solicitud_atendida(
            solicitud_id,
            atendida_por_id=actor.id,
            atendida_en=self._reloj(),
        )
        if actualizada is None:
            raise RecursoInstitucionNoEncontradoError(
                f"No existe una solicitud operativa con identificador '{solicitud_id}'."
            )
        if not ya_atendida:
            self._auditar(
                actor,
                tipo="Estado",
                entidad=f"Solicitud · {actualizada.asunto}",
                antes="Pendiente",
                despues="Atendida",
                ip=ip,
                entidad_id=actualizada.id,
            )
        return self._serializar_solicitud(actualizada)

    # --- Trimestres (RF05, RF27, RF30) ----------------------------------------------------------

    def listar_trimestres(self) -> ListaTrimestresOut:
        """Lista los trimestres del año lectivo vigente con su versión actual."""
        anio = self.obtener_anio_vigente()
        trimestres = self._listar_trimestres_o_error(anio.id)
        actual = self._trimestre_vigente(trimestres)
        total_secciones = len(self._repo.listar_secciones(anio.id))
        pendientes_cierre = 0 if actual.estado == "cerrado" else total_secciones
        return ListaTrimestresOut(
            anio_lectivo=anio.anio,
            trimestre_actual_corto=_NOMBRE_CORTO_TRIMESTRE[actual.numero],
            trimestres=[self._serializar_trimestre(t, pendientes_cierre) for t in trimestres],
        )

    def abrir_anio_lectivo(
        self,
        actor: UsuarioAutenticado,
        datos: AnioLectivoCreateIn,
        *,
        ip: str,
    ) -> ListaTrimestresOut:
        """Abre el año lectivo con sus tres trimestres Aperturado y lo deja como único vigente (RF05)."""
        if actor.rol != "administrador":
            raise PermisoInstitucionDenegadoError("Solo el Administrador puede abrir el año lectivo.")
        trimestres = reglas.validar_trimestres_nuevos(
            datos.anio,
            [reglas.TrimestreNuevo(t.numero, t.fecha_inicio, t.fecha_fin) for t in datos.trimestres],
        )
        vigente = self._repo.obtener_anio_vigente()
        estados_vigente = (
            [reglas.estado_bd_a_trimestre(t.estado) for t in self._repo.listar_trimestres(vigente.id)]
            if vigente is not None
            else []
        )
        reglas.validar_apertura_anio(
            datos.anio,
            anios_existentes=self._repo.listar_anios_lectivos(),
            anio_vigente=vigente.anio if vigente is not None else None,
            estados_vigente=estados_vigente,
        )

        self._repo.desmarcar_anio_vigente()
        anio = self._repo.crear_anio_lectivo(
            anio=datos.anio,
            fecha_inicio=trimestres[0].fecha_inicio,
            fecha_fin=trimestres[-1].fecha_fin,
        )
        if anio is None:
            raise AnioLectivoDuplicadoError(
                "Otro usuario abrió un año lectivo al mismo tiempo. Recarga la página para ver el año vigente."
            )
        self._repo.crear_trimestres(
            anio.id,
            [
                {
                    "numero": t.numero,
                    "nombre": reglas.NOMBRES_TRIMESTRE[t.numero],
                    "fechaInicio": t.fecha_inicio,
                    "fechaFin": t.fecha_fin,
                }
                for t in trimestres
            ],
        )
        self._auditar(
            actor,
            tipo="Estado",
            entidad=f"Año lectivo {datos.anio}",
            antes=None,
            despues=f"Aperturado con {len(trimestres)} trimestres",
            ip=ip,
            entidad_id=anio.id,
        )
        return self.listar_trimestres()

    def actualizar_fechas_trimestre(
        self,
        actor: UsuarioAutenticado,
        trimestre_numero: int,
        datos: FechasTrimestreIn,
        *,
        ip: str,
    ) -> TrimestreAdminOut:
        """Corrige las fechas de un trimestre Aperturado sin solaparse con los otros (RF05)."""
        if actor.rol != "administrador":
            raise PermisoInstitucionDenegadoError("Solo el Administrador puede corregir las fechas de un trimestre.")
        anio = self.obtener_anio_vigente()
        trimestres = self._listar_trimestres_o_error(anio.id)
        trimestre = next((t for t in trimestres if t.numero == trimestre_numero), None)
        if trimestre is None:
            raise RecursoInstitucionNoEncontradoError(f"No existe un trimestre con identificador {trimestre_numero}.")

        version_esperada = self._resolver_version_esperada(trimestre.version, datos.version)
        nuevo = reglas.TrimestreNuevo(trimestre.numero, datos.fecha_inicio, datos.fecha_fin)
        reglas.validar_edicion_fechas(
            anio.anio,
            reglas.estado_bd_a_trimestre(trimestre.estado),
            nuevo,
            [reglas.TrimestreNuevo(t.numero, t.fechaInicio, t.fechaFin) for t in trimestres if t.id != trimestre.id],
        )

        antes = f"{trimestre.fechaInicio.isoformat()} – {trimestre.fechaFin.isoformat()}"
        actualizado = self._repo.actualizar_trimestre_optimista(
            trimestre.id, version_esperada, fechaInicio=datos.fecha_inicio, fechaFin=datos.fecha_fin
        )
        if actualizado is None:
            raise ConflictoVersionTrimestreError(
                "El trimestre fue modificado concurrentemente por otro usuario. Recarga e intenta nuevamente."
            )
        # Las fechas del año lectivo se derivan del inicio del I Trimestre y el fin del III.
        if trimestre.numero == reglas.NUMEROS_TRIMESTRE[0]:
            self._repo.actualizar_fechas_anio(anio.id, fechaInicio=datos.fecha_inicio)
        elif trimestre.numero == reglas.NUMEROS_TRIMESTRE[-1]:
            self._repo.actualizar_fechas_anio(anio.id, fechaFin=datos.fecha_fin)

        self._auditar(
            actor,
            tipo="Estado",
            entidad=f"{trimestre.nombre} {anio.anio}",
            antes=antes,
            despues=f"{datos.fecha_inicio.isoformat()} – {datos.fecha_fin.isoformat()}",
            ip=ip,
            entidad_id=trimestre.id,
        )
        return self._serializar_trimestre(actualizado, len(self._repo.listar_secciones(anio.id)))

    def ejecutar_transicion_trimestre(
        self,
        actor: UsuarioAutenticado,
        trimestre_numero: int,
        datos: TransicionTrimestreIn,
        *,
        ip: str,
    ) -> TrimestreAdminOut:
        """Valida permisos, versión optimista y reglas para avanzar o reabrir un trimestre."""
        reglas.validar_permiso_transicion(actor.rol, datos.accion)
        anio = self.obtener_anio_vigente()
        trimestre = self._repo.obtener_trimestre_por_numero(anio.id, trimestre_numero)
        if trimestre is None:
            raise RecursoInstitucionNoEncontradoError(
                f"No existe un trimestre con identificador {trimestre_numero}."
            )

        version_esperada = self._resolver_version_esperada(trimestre.version, datos.version)
        estado_anterior = reglas.estado_bd_a_trimestre(trimestre.estado)
        nuevo_estado, es_reapertura = reglas.validar_transicion_trimestre(
            estado_actual=estado_anterior,
            accion=datos.accion,
            motivo=datos.motivo,
            acta_emitida_siagie=datos.acta_emitida_siagie,
            documento_ugel=datos.documento_ugel,
        )

        campos: dict[str, Any] = {"estado": reglas.estado_trimestre_a_bd(nuevo_estado)}
        if es_reapertura:
            campos["reabierto"] = True
            campos["libretaPublicada"] = False
            campos["libretaPublicadaEn"] = None
            campos["motivoReapertura"] = (datos.motivo or "").strip()
            campos["documentoUgel"] = (datos.documento_ugel or "").strip() if datos.acta_emitida_siagie else None

        actualizado = self._repo.actualizar_trimestre_optimista(trimestre.id, version_esperada, **campos)
        if actualizado is None:
            raise ConflictoVersionTrimestreError(
                "El trimestre fue modificado concurrentemente por otro usuario. Recarga e intenta nuevamente."
            )

        if es_reapertura:
            entidad_reapertura = self._armar_entidad_reapertura(
                trimestre.nombre,
                motivo=(datos.motivo or "").strip(),
                documento_ugel=(datos.documento_ugel or "").strip() if datos.acta_emitida_siagie else "",
            )
            self._auditar(
                actor,
                tipo="Reapertura",
                entidad=entidad_reapertura,
                antes=estado_anterior,
                despues=nuevo_estado,
                ip=ip,
                entidad_id=trimestre.id,
            )
        else:
            self._auditar(
                actor,
                tipo="Estado",
                entidad=trimestre.nombre,
                antes=estado_anterior,
                despues=nuevo_estado,
                ip=ip,
                entidad_id=trimestre.id,
            )

        pendientes_cierre = 0 if nuevo_estado == "Cerrado" else len(self._repo.listar_secciones(anio.id))
        return self._serializar_trimestre(actualizado, pendientes_cierre)

    def publicar_libreta_trimestre(
        self,
        actor: UsuarioAutenticado,
        trimestre_numero: int,
        *,
        version: int | None = None,
        ip: str,
    ) -> TrimestreAdminOut:
        """Publica la libreta de un trimestre cerrado verificando rol y versión optimista."""
        reglas.validar_permiso_publicacion(actor.rol)
        anio = self.obtener_anio_vigente()
        trimestre = self._repo.obtener_trimestre_por_numero(anio.id, trimestre_numero)
        if trimestre is None:
            raise RecursoInstitucionNoEncontradoError(
                f"No existe un trimestre con identificador {trimestre_numero}."
            )

        version_esperada = self._resolver_version_esperada(trimestre.version, version)
        estado_actual = reglas.estado_bd_a_trimestre(trimestre.estado)
        reglas.validar_publicacion_libreta(
            estado_actual=estado_actual,
            libreta_publicada=trimestre.libretaPublicada,
        )

        actualizado = self._repo.actualizar_trimestre_optimista(
            trimestre.id,
            version_esperada,
            libretaPublicada=True,
            libretaPublicadaEn=self._reloj(),
        )
        if actualizado is None:
            raise ConflictoVersionTrimestreError(
                "El trimestre fue modificado concurrentemente por otro usuario. Recarga e intenta nuevamente."
            )

        self._auditar(
            actor,
            tipo="Libreta",
            entidad=f"Libreta del {trimestre.nombre}",
            antes="No publicada",
            despues="Publicada",
            ip=ip,
            entidad_id=trimestre.id,
        )
        return self._serializar_trimestre(actualizado, 0)

    # --- Secciones (RF03) -----------------------------------------------------------------------

    def listar_secciones(self, nivel: NivelCatalogo | str, grado: int) -> ListaSeccionesOut:
        """Lista secciones filtradas por nivel y grado, conteo de ocupación y personal disponible."""
        try:
            nivel_bd = reglas.nivel_a_bd(nivel)
        except ValueError as error:
            raise DatosCatalogoInvalidosError(f"Nivel educativo no válido: '{nivel}'.") from error

        anio = self.obtener_anio_vigente()
        del_nivel = self._repo.listar_secciones(anio.id, nivel=nivel_bd)
        del_grado = sorted((s for s in del_nivel if s.grado == grado), key=lambda s: s.letra)
        ocupadas = {s.letra for s in del_grado}
        libres = [letra for letra in reglas.LETRAS_SECCION_PERMITIDAS if letra not in ocupadas]

        conteos = self._ocupacion().contar_por_secciones(self._sesion, [s.id for s in del_grado])  # type: ignore[arg-type]
        personal = self._directorio().listar_personal_activo(self._sesion)  # type: ignore[arg-type]
        personal_por_id = {p.personal_id: p for p in personal}

        docentes = self._personal_disponible(personal, "docente")
        auxiliares = self._personal_disponible(personal, "auxiliar")

        return ListaSeccionesOut(
            nivel=nivel,  # type: ignore[arg-type]
            grado=grado,
            total_en_nivel=len(del_nivel),
            secciones=[
                self._serializar_seccion(sec, personal_por_id, conteos.get(sec.id, 0))
                for sec in del_grado
            ],
            letras_disponibles=libres,
            docentes_disponibles=docentes,
            auxiliares_disponibles=auxiliares,
        )

    def crear_seccion(
        self,
        actor: UsuarioAutenticado,
        datos: SeccionCreateIn,
        *,
        ip: str,
    ) -> SeccionAdminOut:
        """Crea una sección escolar validando letra disponible A–P y resolviendo personal por ID."""
        if datos.nivel not in reglas.MAX_GRADO_POR_NIVEL:
            raise DatosCatalogoInvalidosError(f"Nivel educativo no válido: '{datos.nivel}'.")
        anio = self.obtener_anio_vigente()
        nivel_bd = reglas.nivel_a_bd(datos.nivel)
        existentes = self._repo.listar_secciones(anio.id, nivel=nivel_bd, grado=datos.grado)
        letra_norm = reglas.validar_nueva_seccion(
            nivel=datos.nivel,
            grado=datos.grado,
            letra=datos.letra,
            letras_existentes=[s.letra for s in existentes],
        )

        personal = self._directorio().listar_personal_activo(self._sesion)  # type: ignore[arg-type]
        tutor_id, tutor_nombre = self._resolver_personal(
            personal,
            datos.tutor_id,
            campo="tutor",
            cargo_permitido="docente",
        )
        auxiliar_id, _ = self._resolver_personal(
            personal,
            datos.auxiliar_id,
            campo="auxiliar",
            cargo_permitido="auxiliar",
            etiqueta_por_defecto="Tutor(a) de la sección" if datos.nivel == "Primaria" else "Sin asignar",
        )

        creada = self._repo.crear_seccion(
            anio_lectivo_id=anio.id,
            nivel=nivel_bd,
            grado=datos.grado,
            letra=letra_norm,
            tutor_id=tutor_id,
            auxiliar_id=auxiliar_id,
        )
        self._auditar(
            actor,
            tipo="Asignación",
            entidad=f"Sección {datos.grado}.° {letra_norm} · {datos.nivel}",
            antes="—",
            despues=f"Creada · tutor(a) {tutor_nombre}",
            ip=ip,
            entidad_id=creada.id,
        )
        personal_por_id = {p.personal_id: p for p in personal}
        return self._serializar_seccion(creada, personal_por_id, 0)

    def actualizar_seccion(
        self,
        actor: UsuarioAutenticado,
        seccion_id: uuid.UUID,
        datos: SeccionUpdateIn,
        *,
        ip: str,
    ) -> SeccionAdminOut:
        """Actualiza el tutor(a) y/o auxiliar de una sección por identificador registrando auditoría."""
        sec = self._repo.obtener_seccion(seccion_id)
        if sec is None:
            raise RecursoInstitucionNoEncontradoError(f"No existe la sección '{seccion_id}'.")

        nivel_ui = reglas.nivel_bd_a_etiqueta(sec.nivel)
        personal = self._directorio().listar_personal_activo(self._sesion)  # type: ignore[arg-type]
        personal_por_id = {p.personal_id: p for p in personal}
        nombres_por_id = {p.personal_id: p.nombre_completo for p in personal}

        tutor_actual = nombres_por_id.get(sec.tutorId, "Sin asignar") if sec.tutorId else "Sin asignar"
        auxiliar_actual = _etiqueta_auxiliar_seccion(nivel_ui, sec.tutorId, sec.auxiliarId, nombres_por_id)

        campos: dict[str, Any] = {}
        auditorias: list[tuple[str, str, str]] = []
        etiqueta = f"{sec.grado}.° {sec.letra}"

        if "tutor_id" in datos.model_fields_set:
            nuevo_tutor_id, nuevo_tutor_nombre = self._resolver_personal(
                personal,
                datos.tutor_id,
                campo="tutor",
                cargo_permitido="docente",
            )
            if nuevo_tutor_id != sec.tutorId or nuevo_tutor_nombre != tutor_actual:
                campos["tutorId"] = nuevo_tutor_id
                auditorias.append((f"Tutor(a) · {etiqueta}", tutor_actual, nuevo_tutor_nombre))

        if "auxiliar_id" in datos.model_fields_set:
            defecto_aux = "Tutor(a) de la sección" if nivel_ui == "Primaria" else "Sin asignar"
            nuevo_aux_id, nuevo_aux_nombre = self._resolver_personal(
                personal,
                datos.auxiliar_id,
                campo="auxiliar",
                cargo_permitido="auxiliar",
                etiqueta_por_defecto=defecto_aux,
            )
            if nuevo_aux_id != sec.auxiliarId or nuevo_aux_nombre != auxiliar_actual:
                campos["auxiliarId"] = nuevo_aux_id
                auditorias.append((f"Auxiliar · {etiqueta}", auxiliar_actual, nuevo_aux_nombre))

        actualizada = self._repo.actualizar_seccion(sec.id, **campos) if campos else sec
        for entidad_aud, antes, despues in auditorias:
            self._auditar(
                actor,
                tipo="Asignación",
                entidad=entidad_aud,
                antes=antes,
                despues=despues,
                ip=ip,
                entidad_id=sec.id,
            )
        cantidad = self._ocupacion().contar_en_seccion(self._sesion, sec.id)  # type: ignore[arg-type]
        return self._serializar_seccion(actualizada, personal_por_id, cantidad)

    def eliminar_seccion(
        self,
        actor: UsuarioAutenticado,
        seccion_id: uuid.UUID,
        *,
        ip: str,
    ) -> EliminacionSeccionOut:
        """Elimina una sección solo si no tiene estudiantes matriculados ni historial (RF03, ADR-008)."""
        sec = self._repo.obtener_seccion(seccion_id)
        if sec is None:
            raise RecursoInstitucionNoEncontradoError(f"No existe la sección '{seccion_id}'.")

        cantidad = self._ocupacion().contar_en_seccion(self._sesion, seccion_id)  # type: ignore[arg-type]
        reglas.validar_eliminacion_seccion(cantidad)

        nivel_ui = reglas.nivel_bd_a_etiqueta(sec.nivel)
        etiqueta = f"{sec.grado}.° {sec.letra}"
        self._repo.eliminar_seccion(seccion_id)
        self._auditar(
            actor,
            tipo="Asignación",
            entidad=f"Sección {etiqueta} · {nivel_ui}",
            antes="Existente",
            despues="Eliminada",
            ip=ip,
            entidad_id=sec.id,
        )
        return EliminacionSeccionOut(
            seccion_id=str(seccion_id),
            eliminada=True,
            mensaje=f"Sección {etiqueta} eliminada.",
        )

    # --- Catálogo CNEB y asignaciones docentes (RF03, RF04) -------------------------------------

    def listar_catalogo_asignaturas(self, nivel: NivelAsignaturas | str) -> CatalogoAsignaturasOut:
        """Devuelve las áreas curriculares y competencias oficiales CNEB ordenadas."""
        if nivel == "Transversales":
            transversales = self._repo.listar_competencias(solo_transversales=True)
            asignaturas = (
                [
                    AsignaturaCatalogoOut(
                        nombre="Competencias transversales",
                        nivel="Transversales",
                        competencias=[
                            CompetenciaAreaCnebOut(codigo=c.codigo, descripcion=c.nombre)
                            for c in transversales
                        ],
                    )
                ]
                if transversales
                else []
            )
            return CatalogoAsignaturasOut(
                nivel="Transversales",
                total_asignaturas=len(asignaturas),
                total_competencias=sum(len(a.competencias) for a in asignaturas),
                asignaturas=asignaturas,
            )

        try:
            nivel_bd = reglas.nivel_a_bd(nivel)
        except ValueError as error:
            raise DatosCatalogoInvalidosError(f"Nivel educativo no válido: '{nivel}'.") from error

        asignaturas_bd = self._repo.listar_asignaturas(nivel=nivel_bd)
        competencias_bd = self._repo.listar_competencias(asignatura_ids=[a.id for a in asignaturas_bd])
        por_asignatura: dict[uuid.UUID, list[CompetenciaAreaCnebOut]] = {a.id: [] for a in asignaturas_bd}
        for comp in competencias_bd:
            if comp.asignaturaId in por_asignatura:
                por_asignatura[comp.asignaturaId].append(
                    CompetenciaAreaCnebOut(codigo=comp.codigo, descripcion=comp.nombre)
                )

        asignaturas_out = [
            AsignaturaCatalogoOut(
                id=str(asig.id),
                activa=asig.activa,
                nombre=asig.nombre,
                nivel=nivel,  # type: ignore[arg-type]
                competencias=por_asignatura.get(asig.id, []),
            )
            for asig in asignaturas_bd
        ]
        return CatalogoAsignaturasOut(
            nivel=nivel,  # type: ignore[arg-type]
            total_asignaturas=len(asignaturas_out),
            total_competencias=sum(len(a.competencias) for a in asignaturas_out),
            asignaturas=asignaturas_out,
        )

    def cambiar_estado_asignatura(
        self,
        actor: UsuarioAutenticado,
        asignatura_id: uuid.UUID,
        datos: EstadoAsignaturaIn,
        *,
        ip: str,
    ) -> AsignaturaCatalogoOut:
        """Activa o desactiva un área del catálogo oficial sin borrar nada (RF03)."""
        if actor.rol != "administrador":
            raise PermisoInstitucionDenegadoError("Solo el Administrador puede activar o desactivar áreas.")
        asignatura = self._repo.obtener_asignatura_por_id(asignatura_id)
        if asignatura is None:
            raise RecursoInstitucionNoEncontradoError(f"No existe el área curricular '{asignatura_id}'.")
        nivel_ui = reglas.nivel_bd_a_etiqueta(asignatura.nivel)

        if asignatura.activa != datos.activa:
            if not datos.activa:
                anio = self._repo.obtener_anio_vigente()
                secciones = (
                    self._repo.listar_secciones_con_asignacion(anio.id, asignatura.id) if anio is not None else []
                )
                reglas.validar_desactivacion_area(
                    asignatura.nombre,
                    [f"{s.grado}.° {s.letra}" for s in sorted(secciones, key=lambda s: (s.grado, s.letra))],
                )
            antes = _etiqueta_estado_area(asignatura.activa)
            asignatura = self._repo.actualizar_asignatura(asignatura.id, activa=datos.activa)
            self._auditar(
                actor,
                tipo="Estado",
                entidad=f"{asignatura.nombre} ({nivel_ui})",
                antes=antes,
                despues=_etiqueta_estado_area(datos.activa),
                ip=ip,
                entidad_id=asignatura.id,
            )

        competencias = self._repo.listar_competencias(asignatura_ids=[asignatura.id])
        return AsignaturaCatalogoOut(
            id=str(asignatura.id),
            activa=asignatura.activa,
            nombre=asignatura.nombre,
            nivel=nivel_ui,  # type: ignore[arg-type]
            competencias=[CompetenciaAreaCnebOut(codigo=c.codigo, descripcion=c.nombre) for c in competencias],
        )

    def listar_asignaciones(self, seccion_id: uuid.UUID) -> ListaAsignacionesOut:
        """Lista la plana docente titular y suplente por asignatura de una sección."""
        sec = self._repo.obtener_seccion(seccion_id)
        if sec is None:
            raise RecursoInstitucionNoEncontradoError(f"No existe la sección '{seccion_id}'.")

        nivel_ui = reglas.nivel_bd_a_etiqueta(sec.nivel)
        asignaturas_bd = self._repo.listar_asignaturas(nivel=sec.nivel, solo_activas=True)
        asignaciones_bd = self._repo.listar_asignaciones_seccion(sec.id)
        mapa_asig = {a.asignaturaId: a for a in asignaciones_bd}

        personal = self._directorio().listar_personal_activo(self._sesion)  # type: ignore[arg-type]
        personal_por_id = {p.personal_id: p for p in personal}
        nombres_por_id = {p.personal_id: p.nombre_completo for p in personal}
        docentes_disponibles = self._personal_disponible(personal, "docente")

        filas: list[AsignacionDocenteOut] = []
        for asig in asignaturas_bd:
            registro = mapa_asig.get(asig.id)
            titular_id = registro.titularId if registro else None
            suplente_id = registro.suplenteId if registro else None
            tit_obj = personal_por_id.get(titular_id) if titular_id else None
            sup_obj = personal_por_id.get(suplente_id) if suplente_id else None
            titular = tit_obj.nombre_completo if tit_obj else ""
            suplente = sup_obj.nombre_completo if sup_obj else ""
            filas.append(
                AsignacionDocenteOut(
                    seccion_id=str(sec.id),
                    asignatura=asig.nombre,
                    titular_id=str(titular_id) if titular_id else None,
                    titular=titular,
                    suplente_id=str(suplente_id) if suplente_id else None,
                    suplente=suplente,
                    alerta=reglas.calcular_alerta_asignacion(
                        titular,
                        suplente,
                        titular_estado=tit_obj.estado_cuenta if tit_obj else None,
                        suplente_estado=sup_obj.estado_cuenta if sup_obj else None,
                        titular_cargo=tit_obj.cargo if tit_obj else None,
                        suplente_cargo=sup_obj.cargo if sup_obj else None,
                    ),
                )
            )

        tutor_obj = personal_por_id.get(sec.tutorId) if sec.tutorId else None
        aux_obj = personal_por_id.get(sec.auxiliarId) if sec.auxiliarId else None
        alerta_seccion = reglas.calcular_alerta_seccion(
            tutor_estado=tutor_obj.estado_cuenta if tutor_obj else None,
            tutor_cargo=tutor_obj.cargo if tutor_obj else None,
            auxiliar_estado=aux_obj.estado_cuenta if aux_obj else None,
            auxiliar_cargo=aux_obj.cargo if aux_obj else None,
        )

        return ListaAsignacionesOut(
            seccion_id=str(sec.id),
            seccion_nombre=f"{sec.grado}.° {sec.letra}",
            nivel=nivel_ui,  # type: ignore[arg-type]
            grado=sec.grado,
            tutor_id=str(sec.tutorId) if sec.tutorId else None,
            tutor=nombres_por_id.get(sec.tutorId, "Sin asignar") if sec.tutorId else "Sin asignar",
            auxiliar_id=str(sec.auxiliarId) if sec.auxiliarId else None,
            auxiliar=_etiqueta_auxiliar_seccion(nivel_ui, sec.tutorId, sec.auxiliarId, nombres_por_id),
            alerta_seccion=alerta_seccion,
            alertas_pendientes=sum(1 for f in filas if f.alerta),
            asignaciones=filas,
            docentes_disponibles=docentes_disponibles,
        )

    def actualizar_asignacion(
        self,
        actor: UsuarioAutenticado,
        datos: AsignacionDocenteUpdateIn,
        *,
        ip: str,
    ) -> AsignacionDocenteOut:
        """Actualiza el docente titular y/o suplente de una asignatura por ID y registra auditoría."""
        try:
            seccion_uuid = uuid.UUID(datos.seccion_id)
        except ValueError as error:
            raise RecursoInstitucionNoEncontradoError(f"No existe la sección '{datos.seccion_id}'.") from error

        sec = self._repo.obtener_seccion(seccion_uuid)
        if sec is None:
            raise RecursoInstitucionNoEncontradoError(f"No existe la sección '{datos.seccion_id}'.")

        asignatura = self._resolver_asignatura(sec.nivel, datos.asignatura)
        personal = self._directorio().listar_personal_activo(self._sesion)  # type: ignore[arg-type]
        personal_por_id = {p.personal_id: p for p in personal}
        nombres_por_id = {p.personal_id: p.nombre_completo for p in personal}

        actual = self._repo.obtener_asignacion(sec.id, asignatura.id)
        titular_id_actual = actual.titularId if actual else None
        suplente_id_actual = actual.suplenteId if actual else None
        titular_actual = nombres_por_id.get(titular_id_actual, "") if titular_id_actual else ""
        suplente_actual = nombres_por_id.get(suplente_id_actual, "") if suplente_id_actual else ""

        actualizar_titular = "titular_id" in datos.model_fields_set
        actualizar_suplente = "suplente_id" in datos.model_fields_set

        if actualizar_titular:
            nuevo_tit_id, nuevo_tit_nombre = self._resolver_personal(
                personal,
                datos.titular_id,
                campo="titular",
                cargo_permitido="docente",
                etiqueta_por_defecto="",
            )
        else:
            nuevo_tit_id, nuevo_tit_nombre = titular_id_actual, titular_actual

        if actualizar_suplente:
            nuevo_sup_id, nuevo_sup_nombre = self._resolver_personal(
                personal,
                datos.suplente_id,
                campo="suplente",
                cargo_permitido="docente",
                etiqueta_por_defecto="",
            )
        else:
            nuevo_sup_id, nuevo_sup_nombre = suplente_id_actual, suplente_actual

        reglas.validar_titular_distinto_suplente(
            str(nuevo_tit_id) if nuevo_tit_id else None,
            str(nuevo_sup_id) if nuevo_sup_id else None,
        )

        guardada = self._repo.guardar_asignacion(
            seccion_id=sec.id,
            asignatura_id=asignatura.id,
            titular_id=nuevo_tit_id,
            suplente_id=nuevo_sup_id,
        )

        etiqueta = f"{sec.grado}.° {sec.letra}"
        if actualizar_titular and (nuevo_tit_id != titular_id_actual or nuevo_tit_nombre != titular_actual):
            self._auditar(
                actor,
                tipo="Asignación",
                entidad=f"{asignatura.nombre} · {etiqueta} · titular",
                antes=titular_actual or "Sin asignar",
                despues=nuevo_tit_nombre or "Sin asignar",
                ip=ip,
                entidad_id=guardada.id,
            )
        if actualizar_suplente and (nuevo_sup_id != suplente_id_actual or nuevo_sup_nombre != suplente_actual):
            self._auditar(
                actor,
                tipo="Asignación",
                entidad=f"{asignatura.nombre} · {etiqueta} · suplente",
                antes=suplente_actual or "Sin suplente",
                despues=nuevo_sup_nombre or "Sin suplente",
                ip=ip,
                entidad_id=guardada.id,
            )

        tit_obj = personal_por_id.get(nuevo_tit_id) if nuevo_tit_id else None
        sup_obj = personal_por_id.get(nuevo_sup_id) if nuevo_sup_id else None
        return AsignacionDocenteOut(
            seccion_id=str(sec.id),
            asignatura=asignatura.nombre,
            titular_id=str(nuevo_tit_id) if nuevo_tit_id else None,
            titular=nuevo_tit_nombre,
            suplente_id=str(nuevo_sup_id) if nuevo_sup_id else None,
            suplente=nuevo_sup_nombre,
            alerta=reglas.calcular_alerta_asignacion(
                nuevo_tit_nombre,
                nuevo_sup_nombre,
                titular_estado=tit_obj.estado_cuenta if tit_obj else None,
                suplente_estado=sup_obj.estado_cuenta if sup_obj else None,
                titular_cargo=tit_obj.cargo if tit_obj else None,
                suplente_cargo=sup_obj.cargo if sup_obj else None,
            ),
        )

    # --- Consultas consumidas por matriculas.service --------------------------------------------

    def buscar_anio_vigente(self) -> Any | None:
        """Devuelve el año lectivo vigente o None, para consultas que deben funcionar sin año configurado."""
        return self._repo.obtener_anio_vigente()

    def obtener_anio_vigente(self) -> Any:
        """Devuelve el año lectivo vigente o lanza 404 si no existe."""
        anio = self._repo.obtener_anio_vigente()
        if anio is None:
            raise SinAnioLectivoVigenteError(
                "No existe un año lectivo vigente. El Administrador debe abrirlo primero en «Año y trimestres»."
            )
        return anio

    def obtener_info_seccion(self, seccion_id: uuid.UUID) -> InfoSeccion:
        """Devuelve los metadatos públicos de una sección por UUID."""
        sec = self._repo.obtener_seccion(seccion_id)
        if sec is None:
            raise RecursoInstitucionNoEncontradoError(f"No existe la sección '{seccion_id}'.")
        nombres_por_id = self._mapa_personal()
        return self._a_info_seccion(sec, nombres_por_id)

    def listar_info_secciones_grado(
        self,
        anio_lectivo_id: uuid.UUID,
        nivel_etiqueta: str,
        grado: int,
    ) -> list[InfoSeccion]:
        """Lista los metadatos de todas las secciones de un grado y nivel."""
        nivel_bd = reglas.nivel_a_bd(nivel_etiqueta)
        secciones = self._repo.listar_secciones(anio_lectivo_id, nivel=nivel_bd, grado=grado)
        nombres_por_id = self._mapa_personal() if secciones else {}
        return [self._a_info_seccion(sec, nombres_por_id) for sec in secciones]

    def obtener_info_secciones_por_ids(self, seccion_ids: list[uuid.UUID]) -> dict[uuid.UUID, InfoSeccion]:
        """Devuelve en lote un mapa `seccion_id -> InfoSeccion`."""
        if not seccion_ids:
            return {}
        secciones = self._repo.obtener_secciones_por_ids(seccion_ids)
        nombres_por_id = self._mapa_personal() if secciones else {}
        return {sec.id: self._a_info_seccion(sec, nombres_por_id) for sec in secciones}

    def secciones_de_docente(self, personal_id: uuid.UUID) -> list[str]:
        """Devuelve las etiquetas de secciones a cargo de un docente (tutor, titular o suplente)."""
        anio = self._repo.obtener_anio_vigente()
        if anio is None:
            return []
        secciones = self._repo.secciones_de_personal(anio.id, personal_id)
        etiquetas: list[str] = []
        vistas: set[str] = set()
        for sec in secciones:
            nombre = f"{sec.grado}.° {sec.letra}"
            if nombre not in vistas:
                vistas.add(nombre)
                etiquetas.append(nombre)
        return etiquetas

    def auxiliar_asignado_a_seccion(self, personal_id: uuid.UUID, seccion_id: uuid.UUID) -> bool:
        """Verifica si el auxiliar pertenece como responsable asignado de la sección (RF19, AC04)."""
        sec = self._repo.obtener_seccion(seccion_id)
        return sec is not None and sec.auxiliarId == personal_id

    def listar_secciones_de_auxiliar(self, personal_id: uuid.UUID) -> list[InfoSeccion]:
        """Lista las secciones del año lectivo vigente asignadas a un auxiliar."""
        anio = self._repo.obtener_anio_vigente()
        if anio is None:
            return []
        secciones = [sec for sec in self._repo.listar_secciones(anio.id) if sec.auxiliarId == personal_id]
        nombres_por_id = self._mapa_personal() if secciones else {}
        return [self._a_info_seccion(sec, nombres_por_id) for sec in secciones]

    def docente_asignado_a_seccion(self, personal_id: uuid.UUID, seccion_id: uuid.UUID) -> bool:
        """Verifica si el docente es tutor, titular o suplente en la sección indicada (RF04, AC04)."""
        sec = self._repo.obtener_seccion(seccion_id)
        if sec is None:
            return False
        if sec.tutorId == personal_id:
            return True
        asignaciones = self._repo.listar_asignaciones_seccion(seccion_id)
        return any(a.titularId == personal_id or a.suplenteId == personal_id for a in asignaciones)

    def listar_trimestres_vigentes_info(self) -> list[InfoTrimestre]:
        """Devuelve los trimestres del año lectivo vigente ordenados por número (1..3)."""
        anio = self.obtener_anio_vigente()
        trimestres = sorted(self._repo.listar_trimestres(anio.id), key=lambda t: t.numero)
        return [
            InfoTrimestre(
                id=t.id,
                anio_lectivo_id=t.anioLectivoId,
                numero=t.numero,
                nombre=t.nombre,
                estado=t.estado,
                libreta_publicada=bool(t.libretaPublicada),
                version=int(t.version),
            )
            for t in trimestres
        ]

    def obtener_trimestre_actual_info(self) -> InfoTrimestre:
        """Devuelve el trimestre activo/en curso del año lectivo vigente."""
        trimestres = self.listar_trimestres_vigentes_info()
        if not trimestres:
            raise RecursoInstitucionNoEncontradoError("No existen trimestres configurados para el año vigente.")
        for t in trimestres:
            if t.estado in {"enEvaluacion", "cierrePreliminar"}:
                return t
        return trimestres[-1]

    def obtener_trimestre_por_numero_o_id(self, identificador: str | int) -> InfoTrimestre:
        """Resuelve un trimestre del año vigente por número (`1..3`) o por UUID."""
        trimestres = self.listar_trimestres_vigentes_info()
        texto = str(identificador).strip()
        for t in trimestres:
            if str(t.numero) == texto or str(t.id) == texto:
                return t
        raise RecursoInstitucionNoEncontradoError(f"No existe el trimestre '{identificador}'.")

    def listar_secciones_vigentes_info(self) -> list[InfoSeccion]:
        """Lista todas las secciones del año lectivo vigente con metadatos públicos."""
        anio = self.obtener_anio_vigente()
        secciones = self._repo.listar_secciones(anio.id)
        nombres = self._mapa_personal() if secciones else {}
        return [self._a_info_seccion(s, nombres) for s in secciones]

    def listar_secciones_de_docente_info(self, personal_id: uuid.UUID) -> list[InfoSeccion]:
        """Lista las secciones del año vigente donde el docente es tutor, titular o suplente."""
        anio = self.obtener_anio_vigente()
        secciones = self._repo.secciones_de_personal(anio.id, personal_id)
        nombres = self._mapa_personal() if secciones else {}
        vistas: set[uuid.UUID] = set()
        salida: list[InfoSeccion] = []
        for s in secciones:
            if s.id not in vistas:
                vistas.add(s.id)
                salida.append(self._a_info_seccion(s, nombres))
        return salida

    def listar_catalogo_cneb_nivel(self, nivel_etiqueta: str) -> list[InfoAsignaturaCneb]:
        """Devuelve las asignaturas curriculares de un nivel con sus competencias y capacidades."""
        nivel_bd = reglas.nivel_a_bd(nivel_etiqueta)
        asignaturas = self._repo.listar_asignaturas(nivel=nivel_bd)
        if not asignaturas:
            return []
        competencias = self._repo.listar_competencias(asignatura_ids=[a.id for a in asignaturas])
        capacidades = self._repo.listar_capacidades([c.id for c in competencias]) if competencias else []
        caps_por_comp: dict[uuid.UUID, list[tuple[uuid.UUID, str]]] = {}
        for cap in capacidades:
            caps_por_comp.setdefault(cap.competenciaId, []).append((cap.id, cap.nombre))
        comps_por_asig: dict[uuid.UUID, list[InfoCompetenciaCneb]] = {}
        for comp in competencias:
            if comp.asignaturaId is None:
                continue
            comps_por_asig.setdefault(comp.asignaturaId, []).append(
                InfoCompetenciaCneb(
                    id=comp.id,
                    asignatura_id=comp.asignaturaId,
                    codigo=comp.codigo,
                    nombre=comp.nombre,
                    es_transversal=bool(comp.esTransversal),
                    capacidades=tuple(caps_por_comp.get(comp.id, [])),
                )
            )
        return [
            InfoAsignaturaCneb(
                id=a.id,
                nombre=a.nombre,
                nivel=reglas.nivel_bd_a_etiqueta(a.nivel),
                competencias=tuple(comps_por_asig.get(a.id, [])),
            )
            for a in asignaturas
        ]

    def listar_competencias_transversales_info(self) -> list[InfoCompetenciaCneb]:
        """Lista las competencias transversales CNEB (excluidas del cálculo de situación final)."""
        comps = self._repo.listar_competencias(solo_transversales=True)
        caps = self._repo.listar_capacidades([c.id for c in comps]) if comps else []
        caps_por_comp: dict[uuid.UUID, list[tuple[uuid.UUID, str]]] = {}
        for cap in caps:
            caps_por_comp.setdefault(cap.competenciaId, []).append((cap.id, cap.nombre))
        return [
            InfoCompetenciaCneb(
                id=c.id,
                asignatura_id=None,
                codigo=c.codigo,
                nombre=c.nombre,
                es_transversal=True,
                capacidades=tuple(caps_por_comp.get(c.id, [])),
            )
            for c in comps
        ]

    def obtener_asignatura_docente_en_seccion(
        self, personal_id: uuid.UUID, seccion_id: uuid.UUID
    ) -> InfoAsignaturaCneb:
        """Devuelve la asignatura CNEB asignada al docente en la sección (o la primera del nivel si es tutor)."""
        info_sec = self.obtener_info_seccion(seccion_id)
        catalogo = self.listar_catalogo_cneb_nivel(info_sec.nivel)
        if not catalogo:
            raise RecursoInstitucionNoEncontradoError(
                f"No existe catálogo de asignaturas configurado para el nivel {info_sec.nivel}."
            )
        asignaciones = self._repo.listar_asignaciones_seccion(seccion_id)
        for asig in asignaciones:
            if asig.titularId == personal_id or asig.suplenteId == personal_id:
                encontrada = next((c for c in catalogo if c.id == asig.asignaturaId), None)
                if encontrada is not None:
                    return encontrada
        return catalogo[0]

    def marcar_trimestre_cerrado(
        self,
        actor: UsuarioAutenticado,
        trimestre_id: uuid.UUID,
        version_esperada: int,
        *,
        ip: str,
    ) -> InfoTrimestre:
        """Transiciona un trimestre de `cierrePreliminar` a `cerrado` con bloqueo optimista (ADR-009)."""
        reglas.validar_permiso_transicion(actor.rol, "cerrar")
        trimestres = self.listar_trimestres_vigentes_info()
        actual = next((t for t in trimestres if t.id == trimestre_id), None)
        if actual is None:
            raise RecursoInstitucionNoEncontradoError(f"No existe el trimestre '{trimestre_id}'.")

        estado_anterior = reglas.estado_bd_a_trimestre(actual.estado)
        reglas.validar_transicion_trimestre(estado_actual=estado_anterior, accion="cerrar")
        actualizado = self._repo.actualizar_trimestre_optimista(
            trimestre_id,
            version_esperada,
            estado="cerrado",
        )
        if actualizado is None:
            raise ConflictoVersionTrimestreError(
                "El trimestre fue modificado concurrentemente. Recarga e intenta nuevamente."
            )
        self._auditar(
            actor,
            tipo="Estado",
            entidad=actualizado.nombre,
            antes=estado_anterior,
            despues="Cerrado",
            ip=ip,
            entidad_id=actualizado.id,
        )
        return InfoTrimestre(
            id=actualizado.id,
            anio_lectivo_id=actualizado.anioLectivoId,
            numero=actualizado.numero,
            nombre=actualizado.nombre,
            estado=actualizado.estado,
            libreta_publicada=bool(actualizado.libretaPublicada),
            version=int(actualizado.version),
        )

    # --- Internos -------------------------------------------------------------------------------

    def _directorio(self) -> DirectorioPersonas:
        return self._directorio_inyectado or obtener_directorio()

    def _ocupacion(self) -> OcupacionSecciones:
        return self._ocupacion_inyectada or obtener_ocupacion()

    def _mapa_personal(self) -> dict[uuid.UUID, str]:
        personal = self._directorio().listar_personal_activo(self._sesion)  # type: ignore[arg-type]
        return {p.personal_id: p.nombre_completo for p in personal}

    def _nombre_actor(self, actor: UsuarioAutenticado) -> str:
        try:
            perfil = self._directorio().perfil_de_usuario(self._sesion, actor.id)  # type: ignore[arg-type]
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
        if self._auditoria is None:
            return
        self._auditoria.registrar(
            tipo=tipo,
            entidad=entidad[:80],
            antes=antes,
            despues=despues,
            usuario=self._nombre_actor(actor),
            rol=etiqueta_rol(actor.rol),
            ip=ip,
            usuario_id=actor.id,
            entidad_id=entidad_id,
        )

    def _listar_trimestres_o_error(self, anio_lectivo_id: uuid.UUID) -> list[Any]:
        trimestres = self._repo.listar_trimestres(anio_lectivo_id)
        if not trimestres:
            raise RecursoInstitucionNoEncontradoError(
                "No existen trimestres configurados para el año lectivo vigente."
            )
        return trimestres

    @staticmethod
    def _trimestre_vigente(trimestres: list[Any]) -> Any:
        return next((t for t in trimestres if t.estado != "cerrado"), trimestres[-1])

    @staticmethod
    def _resolver_version_esperada(version_actual: int, version_enviada: int | None) -> int:
        if version_enviada is None:
            return version_actual
        if version_enviada != version_actual:
            raise ConflictoVersionTrimestreError(
                "El trimestre fue modificado concurrentemente por otro usuario. Recarga e intenta nuevamente."
            )
        return version_enviada

    @staticmethod
    def _armar_entidad_reapertura(nombre_trimestre: str, *, motivo: str, documento_ugel: str) -> str:
        sufijo_ugel = f" · {documento_ugel}" if documento_ugel else ""
        completo = f"{nombre_trimestre} · {motivo}{sufijo_ugel}"
        if len(completo) <= 80:
            return completo
        if sufijo_ugel:
            prefijo = f"{nombre_trimestre}{sufijo_ugel} · "
            return f"{prefijo}{motivo[: max(0, 80 - len(prefijo))]}"[:80]
        return completo[:80]

    def _resolver_asignatura(self, nivel_bd: str, identificador: str) -> Any:
        limpio = identificador.strip()
        asignatura = None
        try:
            asig_uuid = uuid.UUID(limpio)
        except ValueError:
            asig_uuid = None
        if asig_uuid is not None:
            candidata = self._repo.obtener_asignatura_por_id(asig_uuid)
            if candidata is not None and candidata.nivel == nivel_bd:
                asignatura = candidata
        else:
            asignatura = self._repo.obtener_asignatura_por_nombre_y_nivel(limpio, nivel_bd)

        if asignatura is None:
            nivel_ui = reglas.nivel_bd_a_etiqueta(nivel_bd)
            raise RecursoInstitucionNoEncontradoError(
                f"La asignatura '{identificador}' no pertenece al nivel {nivel_ui}."
            )
        if not asignatura.activa:
            raise DatosCatalogoInvalidosError(
                f"El área {asignatura.nombre} está inactiva: actívala en el catálogo antes de asignarle docentes."
            )
        return asignatura

    @staticmethod
    def _personal_disponible(personal: list[PersonalActivo], cargo: str) -> list[PersonalDisponibleOut]:
        return [
            PersonalDisponibleOut(
                id=str(p.personal_id),
                nombre=p.nombre_completo,
                documento_enmascarado=reglas.enmascarar_documento(p.documento),
                estado=p.estado_cuenta,  # type: ignore[arg-type]
            )
            for p in personal
            if p.cargo == cargo and p.estado_cuenta in {"activa", "pendiente"}
        ]

    @staticmethod
    def _resolver_personal(
        personal: list[PersonalActivo],
        personal_id_texto: str | None,
        *,
        campo: str,
        cargo_permitido: str,
        etiqueta_por_defecto: str = "Sin asignar",
        permitir_vacio: bool = True,
    ) -> tuple[uuid.UUID | None, str]:
        limpio = (personal_id_texto or "").strip()
        if not limpio:
            reglas.validar_cargo(
                campo=campo,
                cargo=None,
                permitido=cargo_permitido,
                permitir_vacio=permitir_vacio,
            )
            return None, etiqueta_por_defecto

        try:
            personal_uuid = uuid.UUID(limpio)
        except ValueError as error:
            raise DatosCatalogoInvalidosError(
                f"El identificador de personal para {campo} no es válido: '{limpio}'."
            ) from error

        encontrado = next((p for p in personal if p.personal_id == personal_uuid), None)
        if encontrado is None:
            raise DatosCatalogoInvalidosError(f"No se encontró personal activo para {campo}: '{limpio}'.")
        if encontrado.estado_cuenta == "bloqueada":
            raise DatosCatalogoInvalidosError(
                f"La cuenta de {encontrado.nombre_completo} está bloqueada y no puede asignarse."
            )
        reglas.validar_cargo(
            campo=campo,
            cargo=encontrado.cargo,
            permitido=cargo_permitido,
            permitir_vacio=permitir_vacio,
        )
        return encontrado.personal_id, encontrado.nombre_completo

    @staticmethod
    def _serializar_solicitud(solicitud: Any) -> SolicitudAdminOut:
        tipo_ui = _TIPO_SOLICITUD_BD_A_UI.get(solicitud.tipo, "Cuenta")
        etiqueta_accion = _ETIQUETA_ACCION_SOLICITUD.get(solicitud.tipo, "Ver detalle")
        if solicitud.tipo == "cuenta" and "pendiente" in solicitud.asunto.lower():
            etiqueta_accion = "Ver pendientes"
        return SolicitudAdminOut(
            id=str(solicitud.id),
            tipo=tipo_ui,
            remitente=solicitud.remitenteNombre,
            fecha=_formatear_fecha_solicitud(getattr(solicitud, "creadoEn", None)),
            asunto=solicitud.asunto,
            detalle=solicitud.detalle,
            etiqueta_accion=etiqueta_accion,
            ruta_destino=solicitud.rutaDestino or _RUTA_DEFECTO_SOLICITUD.get(solicitud.tipo, "/"),
            atendida=bool(solicitud.atendida),
            no_leida=False if solicitud.atendida else (not bool(solicitud.leida)),
        )

    @staticmethod
    def _serializar_trimestre(trimestre: Any, pendientes_cierre: int) -> TrimestreAdminOut:
        estado_ui = reglas.estado_bd_a_trimestre(trimestre.estado)
        return TrimestreAdminOut(
            id=trimestre.numero,
            nombre=trimestre.nombre,
            nombre_corto=_NOMBRE_CORTO_TRIMESTRE[trimestre.numero],
            fechas=_formatear_fechas_trimestre(trimestre),
            fecha_inicio=trimestre.fechaInicio,
            fecha_fin=trimestre.fechaFin,
            estado=estado_ui,
            libreta_publicada=bool(trimestre.libretaPublicada),
            reabierto=bool(trimestre.reabierto),
            siguiente_hito=reglas.siguiente_hito_trimestre(
                estado_ui,
                bool(trimestre.libretaPublicada),
                trimestre.numero,
            ),
            secciones_pendientes_cierre=0 if estado_ui == "Cerrado" else pendientes_cierre,
            version=int(trimestre.version),
        )

    @staticmethod
    def _serializar_seccion(
        sec: Any,
        personal_por_id: dict[uuid.UUID, PersonalActivo],
        cantidad_estudiantes: int,
    ) -> SeccionAdminOut:
        nivel_ui = reglas.nivel_bd_a_etiqueta(sec.nivel)
        nombres_por_id = {pid: p.nombre_completo for pid, p in personal_por_id.items()}
        tutor_obj = personal_por_id.get(sec.tutorId) if sec.tutorId else None
        aux_obj = personal_por_id.get(sec.auxiliarId) if sec.auxiliarId else None
        return SeccionAdminOut(
            id=str(sec.id),
            nivel=nivel_ui,  # type: ignore[arg-type]
            grado=sec.grado,
            letra=sec.letra,
            nombre=f"{sec.grado}.° {sec.letra}",
            tutor_id=str(sec.tutorId) if sec.tutorId else None,
            tutor=tutor_obj.nombre_completo if tutor_obj else "Sin asignar",
            auxiliar_id=str(sec.auxiliarId) if sec.auxiliarId else None,
            auxiliar=_etiqueta_auxiliar_seccion(nivel_ui, sec.tutorId, sec.auxiliarId, nombres_por_id),
            cantidad_estudiantes=cantidad_estudiantes,
            alerta=reglas.calcular_alerta_seccion(
                tutor_estado=tutor_obj.estado_cuenta if tutor_obj else None,
                tutor_cargo=tutor_obj.cargo if tutor_obj else None,
                auxiliar_estado=aux_obj.estado_cuenta if aux_obj else None,
                auxiliar_cargo=aux_obj.cargo if aux_obj else None,
            ),
        )

    @staticmethod
    def _a_info_seccion(sec: Any, nombres_por_id: dict[uuid.UUID, str]) -> InfoSeccion:
        return InfoSeccion(
            id=sec.id,
            anio_lectivo_id=sec.anioLectivoId,
            nivel=reglas.nivel_bd_a_etiqueta(sec.nivel),
            grado=sec.grado,
            letra=sec.letra,
            nombre=f"{sec.grado}.° {sec.letra}",
            tutor_id=sec.tutorId,
            tutor_nombre=nombres_por_id.get(sec.tutorId, "Sin asignar") if sec.tutorId else "Sin asignar",
        )
