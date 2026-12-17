"""Capa de negocio del módulo de matrículas: pool sin sección, nómina y contexto escolar (RF21, HU13, ADR-008).

No importa FastAPI ni hace commit: la transacción la confirma la petición (Unit of Work).
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

from sqlalchemy.orm import Session

from app.core.ocupacion import ContextoEstudiante
from app.core.roles import etiqueta_rol
from app.modules.identidad.service import UsuarioAutenticado

from . import reglas
from .exceptions import MatriculaNoEncontradaError, MatriculaSinAnioLectivoError
from .repository import RepositorioMatriculasBD
from .schemas import (
    EstadoEstudianteSeccion,
    EstudianteNominaSeccionOut,
    EstudianteSinMatriculaOut,
    EstudianteSinSeccionOut,
    EstudiantesSinMatriculaOut,
    MoverEstudianteOut,
    NominaSeccionOut,
    OpcionSeccionDestinoOut,
    PoolSinSeccionOut,
    ResumenEstudianteSeccionOut,
)

_NIVEL_BD_A_ETIQUETA: dict[str, str] = {
    "primaria": "Primaria",
    "secundaria": "Secundaria",
}


@dataclass(frozen=True)
class EstudianteActivoSeccion:
    """Resumen mínimo de un estudiante con matrícula activa en una sección."""

    estudiante_id: uuid.UUID
    nombre_completo: str
    documento: str
    codigo_siagie: str


class RepositorioMatriculas(Protocol):
    """Puerto de persistencia del módulo matrículas."""

    def listar_pool(self, anio_lectivo_id: uuid.UUID) -> list[Any]: ...
    def listar_por_seccion(self, seccion_id: uuid.UUID) -> list[Any]: ...
    def obtener_por_estudiante_y_anio(self, estudiante_id: uuid.UUID, anio_lectivo_id: uuid.UUID) -> Any: ...
    def obtener_activas_por_estudiantes(
        self, estudiante_ids: list[uuid.UUID], anio_lectivo_id: uuid.UUID
    ) -> list[Any]: ...
    def contar_en_seccion(self, seccion_id: uuid.UUID) -> int: ...
    def contar_por_secciones(self, seccion_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]: ...
    def guardar(self, matricula: Any) -> Any: ...
    def crear_matricula(
        self,
        *,
        estudiante_id: uuid.UUID,
        anio_lectivo_id: uuid.UUID,
        nivel: str,
        grado: int,
        observacion: str | None = None,
    ) -> Any: ...
    def estudiantes_matriculados_en_anio(
        self, estudiante_ids: list[uuid.UUID], anio_lectivo_id: uuid.UUID
    ) -> set[uuid.UUID]: ...


class InstitucionMatriculas(Protocol):
    """Contrato consumido desde `institucion.service`."""

    def obtener_anio_vigente(self) -> Any: ...
    def buscar_anio_vigente(self) -> Any | None: ...
    def obtener_info_seccion(self, seccion_id: uuid.UUID) -> Any: ...
    def listar_info_secciones_grado(
        self, anio_lectivo_id: uuid.UUID, nivel_etiqueta: str, grado: int
    ) -> list[Any]: ...
    def obtener_info_secciones_por_ids(self, seccion_ids: list[uuid.UUID]) -> dict[uuid.UUID, Any]: ...
    def secciones_de_docente(self, personal_id: uuid.UUID) -> list[str]: ...


class PersonasMatriculas(Protocol):
    """Contrato consumido desde `personas.service`."""

    def datos_estudiantes(self, estudiante_ids: list[uuid.UUID]) -> dict[uuid.UUID, Any]: ...
    def asegurar_ficha_estudiante(self, persona_id: uuid.UUID, codigo_siagie: str) -> Any: ...
    def listar_estudiantes_basicos(self) -> list[Any]: ...


class AuditoriaMatriculas(Protocol):
    """Contrato consumido desde `auditoria.service`."""

    def registrar(
        self,
        *,
        tipo: str,
        entidad: str,
        antes: str | None,
        despues: str | None,
        usuario: str,
        rol: str,
        ip: str | None = None,
        usuario_id: uuid.UUID | None = None,
        entidad_id: uuid.UUID | None = None,
    ) -> Any: ...


def _nivel_etiqueta(nivel_bd: str) -> str:
    return _NIVEL_BD_A_ETIQUETA.get(nivel_bd, nivel_bd)


class ServicioMatriculas:
    """Casos de uso de nómina escolar, pool sin sección y auditoría de asignaciones."""

    def __init__(
        self,
        repositorio: RepositorioMatriculas,
        institucion: InstitucionMatriculas,
        personas: PersonasMatriculas,
        auditoria: AuditoriaMatriculas,
        *,
        resolver_nombre_actor: Callable[[UsuarioAutenticado], str] | None = None,
    ) -> None:
        self._repo = repositorio
        self._institucion = institucion
        self._personas = personas
        self._auditoria = auditoria
        self._resolver_nombre_actor = resolver_nombre_actor or (lambda actor: actor.documento)

    # --- Consultas ------------------------------------------------------------------------------

    def listar_pool_sin_seccion(self, actor: UsuarioAutenticado) -> PoolSinSeccionOut:
        """Lista los estudiantes matriculados en el año vigente que aún no tienen sección."""
        reglas.validar_permiso_matriculas(actor.rol)
        anio = self._anio_vigente_o_falla()
        matriculas = self._repo.listar_pool(anio.id)
        datos_est = self._personas.datos_estudiantes([m.estudianteId for m in matriculas]) if matriculas else {}

        estudiantes: list[EstudianteSinSeccionOut] = []
        for matricula in matriculas:
            info = datos_est.get(matricula.estudianteId)
            nivel = _nivel_etiqueta(matricula.nivel)
            estudiantes.append(
                EstudianteSinSeccionOut(
                    id=str(matricula.estudianteId),
                    nombre=info.nombre_completo if info else str(matricula.estudianteId),
                    codigo=info.codigo_siagie if info else "",
                    nivel=nivel,
                    grado=matricula.grado,
                    nota=matricula.observacion or f"Va a {matricula.grado}.° de {nivel}",
                )
            )
        estudiantes.sort(key=lambda est: est.nombre.lower())
        return PoolSinSeccionOut(total=len(estudiantes), estudiantes=estudiantes)

    def listar_sin_matricula(self, actor: UsuarioAutenticado) -> EstudiantesSinMatriculaOut:
        """Lista cuentas Estudiante sin matrícula en el año vigente, ordenadas alfabéticamente (RF21)."""
        reglas.validar_permiso_matriculas(actor.rol)
        anio = self._anio_vigente_o_falla()
        basicos = self._personas.listar_estudiantes_basicos()
        ids_con_ficha = [b.estudiante_id for b in basicos if b.estudiante_id is not None]
        matriculados = (
            self._repo.estudiantes_matriculados_en_anio(ids_con_ficha, anio.id) if ids_con_ficha else set()
        )
        pendientes = [
            EstudianteSinMatriculaOut(
                persona_id=str(b.persona_id),
                nombre=b.nombre_completo,
                dni=b.documento,
                codigo_siagie=b.codigo_siagie,
            )
            for b in basicos
            if b.estudiante_id is None or b.estudiante_id not in matriculados
        ]
        pendientes.sort(key=lambda est: est.nombre.casefold())
        return EstudiantesSinMatriculaOut(
            total=len(pendientes),
            anio=int(getattr(anio, "anio", 0)),
            estudiantes=pendientes,
        )

    def listar_nomina_seccion(self, actor: UsuarioAutenticado, seccion_id: uuid.UUID) -> NominaSeccionOut:
        """Devuelve la nómina ordenada alfabéticamente de una sección y sus destinos de traslado."""
        reglas.validar_permiso_matriculas(actor.rol)
        anio = self._anio_vigente_o_falla()
        info_seccion = self._seccion_o_falla(seccion_id)
        return self._construir_nomina_seccion(info_seccion, anio.id)

    # --- Mutaciones -----------------------------------------------------------------------------

    def registrar_matricula(
        self,
        actor: UsuarioAutenticado,
        *,
        persona_id: uuid.UUID,
        codigo_siagie: str,
        nivel: str,
        grado: int,
        ip: str,
    ) -> EstudianteSinSeccionOut:
        """Asegura la ficha del estudiante y registra su matrícula del año vigente en el pool sin sección (RF21)."""
        reglas.validar_permiso_matriculas(actor.rol)
        anio = self._anio_vigente_o_falla()
        codigo = reglas.validar_codigo_siagie(codigo_siagie)
        nivel_bd = reglas.validar_grado_para_nivel(nivel, grado)
        nivel_ui = _nivel_etiqueta(nivel_bd)

        ficha = self._personas.asegurar_ficha_estudiante(persona_id, codigo)
        existente = self._repo.obtener_por_estudiante_y_anio(ficha.estudiante_id, anio.id)
        reglas.validar_matricula_nueva(existente)

        nota = f"Va a {grado}.° de {nivel_ui}"
        matricula = self._repo.crear_matricula(
            estudiante_id=ficha.estudiante_id,
            anio_lectivo_id=anio.id,
            nivel=nivel_bd,
            grado=grado,
            observacion=nota,
        )
        anio_num = int(getattr(anio, "anio", 0))
        self._auditar(
            actor,
            entidad=ficha.nombre_completo,
            antes="Sin matrícula",
            despues=f"Matriculada en {grado}.° de {nivel_ui} {anio_num}",
            ip=ip,
            entidad_id=matricula.id,
        )
        return EstudianteSinSeccionOut(
            id=str(ficha.estudiante_id),
            nombre=ficha.nombre_completo,
            codigo=ficha.codigo_siagie,
            nivel=nivel_ui,
            grado=grado,
            nota=nota,
        )

    def asignar_desde_pool(
        self,
        actor: UsuarioAutenticado,
        *,
        estudiante_id: uuid.UUID,
        seccion_id: uuid.UUID,
        ip: str,
    ) -> NominaSeccionOut:
        """Asigna un estudiante del pool sin sección a una sección compatible y registra auditoría."""
        reglas.validar_permiso_matriculas(actor.rol)
        anio = self._anio_vigente_o_falla()
        matricula = self._repo.obtener_por_estudiante_y_anio(estudiante_id, anio.id)
        if matricula is None or matricula.seccionId is not None:
            raise MatriculaNoEncontradaError(
                f"No se encontró al estudiante '{estudiante_id}' en el pool sin sección."
            )

        info_seccion = self._seccion_o_falla(seccion_id)
        reglas.validar_asignacion_desde_pool(
            nivel_estudiante=_nivel_etiqueta(matricula.nivel),
            grado_estudiante=matricula.grado,
            nivel_seccion=info_seccion.nivel,
            grado_seccion=info_seccion.grado,
        )

        matricula.seccionId = seccion_id
        matricula.estado = "activo"
        self._repo.guardar(matricula)

        nombre_est = self._nombre_estudiante(estudiante_id)
        self._auditar(
            actor,
            entidad=nombre_est,
            antes="Sin sección",
            despues=info_seccion.nombre,
            ip=ip,
            entidad_id=matricula.id,
        )
        return self._construir_nomina_seccion(info_seccion, anio.id)

    def mover_estudiante(
        self,
        actor: UsuarioAutenticado,
        *,
        estudiante_id: uuid.UUID,
        seccion_origen_id: uuid.UUID,
        seccion_destino_id: str,
        ip: str,
    ) -> MoverEstudianteOut:
        """Mueve un estudiante a otra sección del mismo grado/nivel o lo retira al pool."""
        reglas.validar_permiso_matriculas(actor.rol)
        anio = self._anio_vigente_o_falla()
        info_origen = self._seccion_o_falla(seccion_origen_id)
        matricula = self._repo.obtener_por_estudiante_y_anio(estudiante_id, anio.id)
        if matricula is None or matricula.seccionId != seccion_origen_id:
            raise MatriculaNoEncontradaError(
                f"El estudiante '{estudiante_id}' no pertenece a la sección '{seccion_origen_id}'."
            )

        nombre_est = self._nombre_estudiante(estudiante_id)
        if reglas.validar_es_retiro_al_pool(seccion_destino_id):
            nivel = _nivel_etiqueta(matricula.nivel)
            matricula.seccionId = None
            matricula.observacion = f"Va a {matricula.grado}.° de {nivel} · retirado de {info_origen.nombre}"
            self._repo.guardar(matricula)
            self._auditar(
                actor,
                entidad=nombre_est,
                antes=info_origen.nombre,
                despues="Sin sección",
                ip=ip,
                entidad_id=matricula.id,
            )
            return MoverEstudianteOut(
                estudiante_id=str(estudiante_id),
                seccion_origen_id=str(seccion_origen_id),
                seccion_destino_id=reglas.SECCION_POOL_ID,
                mensaje=f"{nombre_est} quedó sin sección.",
            )

        destino_uuid = self._parsear_uuid_seccion(seccion_destino_id)
        info_destino = self._seccion_o_falla(destino_uuid)
        reglas.validar_movimiento_seccion(
            seccion_origen_id=str(seccion_origen_id),
            seccion_destino_id=str(destino_uuid),
            nivel_origen=info_origen.nivel,
            grado_origen=info_origen.grado,
            nivel_destino=info_destino.nivel,
            grado_destino=info_destino.grado,
        )

        matricula.seccionId = destino_uuid
        self._repo.guardar(matricula)
        self._auditar(
            actor,
            entidad=nombre_est,
            antes=info_origen.nombre,
            despues=info_destino.nombre,
            ip=ip,
            entidad_id=matricula.id,
        )
        return MoverEstudianteOut(
            estudiante_id=str(estudiante_id),
            seccion_origen_id=str(seccion_origen_id),
            seccion_destino_id=str(destino_uuid),
            mensaje=f"{nombre_est} movido a {info_destino.nombre}.",
        )

    def cambiar_estado(
        self,
        actor: UsuarioAutenticado,
        *,
        estudiante_id: uuid.UUID,
        seccion_id: uuid.UUID,
        estado: str,
        ip: str,
    ) -> NominaSeccionOut:
        """Actualiza el estado escolar de un estudiante en su sección y registra auditoría."""
        reglas.validar_permiso_matriculas(actor.rol)
        anio = self._anio_vigente_o_falla()
        info_seccion = self._seccion_o_falla(seccion_id)
        matricula = self._repo.obtener_por_estudiante_y_anio(estudiante_id, anio.id)
        if matricula is None or matricula.seccionId != seccion_id:
            raise MatriculaNoEncontradaError(
                f"El estudiante '{estudiante_id}' no pertenece a la sección '{seccion_id}'."
            )

        estado_anterior = reglas.estado_bd_a_matricula(matricula.estado)
        matricula.estado = reglas.estado_matricula_a_bd(estado)
        self._repo.guardar(matricula)

        nombre_est = self._nombre_estudiante(estudiante_id)
        self._auditar(
            actor,
            entidad=f"{nombre_est} · {info_seccion.nombre}",
            antes=estado_anterior,
            despues=estado,
            ip=ip,
            entidad_id=matricula.id,
        )
        return self._construir_nomina_seccion(info_seccion, anio.id)

    # --- Internos -------------------------------------------------------------------------------

    def _anio_vigente_o_falla(self) -> Any:
        anio = self._institucion.buscar_anio_vigente()
        if anio is None:
            raise MatriculaSinAnioLectivoError(
                "No existe un año lectivo vigente. El Administrador debe abrirlo primero en «Año y trimestres»."
            )
        return anio

    def _seccion_o_falla(self, seccion_id: uuid.UUID) -> Any:
        seccion = self._institucion.obtener_info_seccion(seccion_id)
        if seccion is None:
            raise MatriculaNoEncontradaError(f"No existe una sección con identificador '{seccion_id}'.")
        return seccion

    @staticmethod
    def _parsear_uuid_seccion(valor: str) -> uuid.UUID:
        try:
            return uuid.UUID(valor)
        except ValueError as error:
            raise MatriculaNoEncontradaError(f"No existe una sección con identificador '{valor}'.") from error

    def _nombre_estudiante(self, estudiante_id: uuid.UUID) -> str:
        datos = self._personas.datos_estudiantes([estudiante_id])
        info = datos.get(estudiante_id)
        return info.nombre_completo if info else str(estudiante_id)

    def _construir_nomina_seccion(self, info_seccion: Any, anio_lectivo_id: uuid.UUID) -> NominaSeccionOut:
        hermanas = self._institucion.listar_info_secciones_grado(
            anio_lectivo_id, info_seccion.nivel, info_seccion.grado
        )
        opciones = [
            OpcionSeccionDestinoOut(id=str(h.id), etiqueta=f"Mover a {h.nombre}")
            for h in hermanas
            if h.id != info_seccion.id
        ]
        matriculas = self._repo.listar_por_seccion(info_seccion.id)
        datos_est = self._personas.datos_estudiantes([m.estudianteId for m in matriculas]) if matriculas else {}
        tutor = info_seccion.tutor_nombre or "Sin asignar"

        estudiantes: list[EstudianteNominaSeccionOut] = []
        for matricula in matriculas:
            info = datos_est.get(matricula.estudianteId)
            codigo = info.codigo_siagie if info else ""
            estado_ui: EstadoEstudianteSeccion = reglas.estado_bd_a_matricula(matricula.estado)  # type: ignore[assignment]
            estudiantes.append(
                EstudianteNominaSeccionOut(
                    id=str(matricula.estudianteId),
                    nombre=info.nombre_completo if info else str(matricula.estudianteId),
                    codigo=codigo,
                    estado=estado_ui,
                    resumen=ResumenEstudianteSeccionOut(
                        codigo_siagie=codigo,
                        dni=info.documento if info else "",
                        apoderado=info.apoderado_principal if info else "",
                        tutor=tutor,
                        asistencia_pct=100,
                        pendientes=0,
                        observaciones=0,
                        areas=[],
                    ),
                )
            )
        estudiantes.sort(key=lambda est: est.nombre.lower())
        return NominaSeccionOut(
            seccion_id=str(info_seccion.id),
            seccion_nombre=info_seccion.nombre,
            nivel=info_seccion.nivel,
            grado=info_seccion.grado,
            total=len(estudiantes),
            opciones_movimiento=opciones,
            estudiantes=estudiantes,
        )

    def listar_estudiantes_activos_seccion(self, seccion_id: uuid.UUID) -> list["EstudianteActivoSeccion"]:
        """Devuelve la nómina activa (estado='activo') de una sección ordenada alfabéticamente."""
        matriculas = [m for m in self._repo.listar_por_seccion(seccion_id) if m.estado == "activo"]
        if not matriculas:
            return []
        datos_est = self._personas.datos_estudiantes([m.estudianteId for m in matriculas])
        resultado = [
            EstudianteActivoSeccion(
                estudiante_id=m.estudianteId,
                nombre_completo=datos_est[m.estudianteId].nombre_completo
                if m.estudianteId in datos_est
                else str(m.estudianteId),
                documento=datos_est[m.estudianteId].documento if m.estudianteId in datos_est else "",
                codigo_siagie=datos_est[m.estudianteId].codigo_siagie if m.estudianteId in datos_est else "",
            )
            for m in matriculas
        ]
        resultado.sort(key=lambda est: est.nombre_completo.lower())
        return resultado

    def _auditar(
        self,
        actor: UsuarioAutenticado,
        *,
        entidad: str,
        antes: str | None,
        despues: str | None,
        ip: str,
        entidad_id: uuid.UUID | None = None,
    ) -> None:
        self._auditoria.registrar(
            tipo="Asignación",
            entidad=entidad,
            antes=antes,
            despues=despues,
            usuario=self._resolver_nombre_actor(actor),
            rol=etiqueta_rol(actor.rol),
            ip=ip,
            usuario_id=actor.id,
            entidad_id=entidad_id,
        )


class OcupacionMatriculasBD:
    """Implementación productiva de `core.ocupacion.OcupacionSecciones` sobre PostgreSQL."""

    def contar_en_seccion(self, sesion: Session, seccion_id: uuid.UUID) -> int:
        return RepositorioMatriculasBD(sesion).contar_en_seccion(seccion_id)

    def contar_por_secciones(self, sesion: Session, seccion_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
        return RepositorioMatriculasBD(sesion).contar_por_secciones(seccion_ids)


class ContextoEscolarBD:
    """Implementación productiva de `core.ocupacion.ContextoEscolar` sin acoplar a `institucion.repository`."""

    def __init__(self, crear_institucion: Callable[[Session], Any] | None = None) -> None:
        self._crear_institucion = crear_institucion

    def contexto_estudiantes(
        self, sesion: Session, estudiante_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, ContextoEstudiante]:
        if not estudiante_ids or self._crear_institucion is None:
            return {}
        institucion = self._crear_institucion(sesion)
        # Sin año lectivo vigente no hay contexto escolar, pero el ingreso del estudiante debe seguir funcionando.
        anio = institucion.buscar_anio_vigente()
        if anio is None:
            return {}

        matriculas = RepositorioMatriculasBD(sesion).obtener_por_estudiantes_y_anio(estudiante_ids, anio.id)
        seccion_ids = list({m.seccionId for m in matriculas if m.seccionId is not None})
        secciones = institucion.obtener_info_secciones_por_ids(seccion_ids) if seccion_ids else {}
        resultado: dict[uuid.UUID, ContextoEstudiante] = {}
        for matricula in matriculas:
            fecha_cambio = getattr(matricula, "actualizadoEn", None)
            if matricula.seccionId is None:
                nivel_ui = _nivel_etiqueta(matricula.nivel)
                resultado[matricula.estudianteId] = ContextoEstudiante(
                    grado_seccion=f"Sin sección · {matricula.grado}.° de {nivel_ui}",
                    tutor="",
                    seccion_id=None,
                    estado_matricula=matricula.estado,
                    fecha_cambio_estado=fecha_cambio,
                )
                continue
            info = secciones.get(matricula.seccionId)
            if info is None:
                continue
            resultado[matricula.estudianteId] = ContextoEstudiante(
                grado_seccion=info.nombre,
                tutor=info.tutor_nombre or "",
                seccion_id=matricula.seccionId,
                estado_matricula=matricula.estado,
                fecha_cambio_estado=fecha_cambio,
            )
        return resultado

    def secciones_de_docente(self, sesion: Session, personal_id: uuid.UUID) -> list[str]:
        if self._crear_institucion is None:
            return []
        institucion = self._crear_institucion(sesion)
        return list(institucion.secciones_de_docente(personal_id))
