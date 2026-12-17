# Spec: institucion · Requirement: Persistencia relacional del catálogo escolar, trimestres y solicitudes operativas (RF03, RF04, RF05, RF18, RF27, RF30, RF31, ADR-008)  # noqa: E501
"""Pruebas unitarias de `ServicioInstitucion` sin base de datos (repositorios y colaboradores falsos)."""

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

import pytest

from app.core.directorio import PerfilPersona, PersonalActivo, ResumenCuentasDirectorio
from app.modules.auditoria.service import ServicioAuditoria
from app.modules.identidad.service import UsuarioAutenticado
from app.modules.institucion.exceptions import (
    AnioLectivoDuplicadoError,
    AreaConAsignacionesError,
    ConflictoVersionTrimestreError,
    DatosCatalogoInvalidosError,
    PermisoInstitucionDenegadoError,
    RecursoInstitucionNoEncontradoError,
    SeccionConEstudiantesError,
    SeccionConHistorialError,
    SeccionDuplicadaError,
    SinAnioLectivoVigenteError,
    TransicionTrimestreInvalidaError,
)
from app.modules.institucion.schemas import (
    AnioLectivoCreateIn,
    AsignacionDocenteUpdateIn,
    EstadoAsignaturaIn,
    FechasTrimestreIn,
    SeccionCreateIn,
    SeccionUpdateIn,
    TransicionTrimestreIn,
)
from app.modules.institucion.service import InfoSeccion, ServicioInstitucion


@dataclass
class _AnioFake:
    id: uuid.UUID
    anio: int
    fechaInicio: date
    fechaFin: date
    vigente: bool = True


@dataclass
class _TrimestreFake:
    id: uuid.UUID
    anioLectivoId: uuid.UUID
    numero: int
    nombre: str
    fechaInicio: date
    fechaFin: date
    estado: str
    libretaPublicada: bool = False
    libretaPublicadaEn: datetime | None = None
    reabierto: bool = False
    motivoReapertura: str | None = None
    documentoUgel: str | None = None
    version: int = 1


@dataclass
class _SeccionFake:
    id: uuid.UUID
    anioLectivoId: uuid.UUID
    nivel: str
    grado: int
    letra: str
    tutorId: uuid.UUID | None = None
    auxiliarId: uuid.UUID | None = None


@dataclass
class _AsignaturaFake:
    id: uuid.UUID
    nombre: str
    nivel: str
    activa: bool = True


@dataclass
class _CompetenciaFake:
    id: uuid.UUID
    asignaturaId: uuid.UUID | None
    codigo: str
    nombre: str
    esTransversal: bool = False
    orden: int = 1


@dataclass
class _AsignacionFake:
    id: uuid.UUID
    seccionId: uuid.UUID
    asignaturaId: uuid.UUID
    titularId: uuid.UUID | None = None
    suplenteId: uuid.UUID | None = None


@dataclass
class _SolicitudFake:
    id: uuid.UUID
    tipo: str
    remitenteId: uuid.UUID | None
    remitenteNombre: str
    asunto: str
    detalle: str
    rutaDestino: str | None
    creadoEn: datetime
    leida: bool = False
    atendida: bool = False
    atendidaEn: datetime | None = None
    atendidaPorId: uuid.UUID | None = None


class _RepoAuditoriaFalso:
    def __init__(self) -> None:
        self.eventos: list[dict[str, Any]] = []

    def insertar(self, **kwargs: Any) -> dict[str, Any]:
        self.eventos.insert(0, kwargs)
        return kwargs

    def listar(self, *, tipo: str | None = None) -> list[Any]:
        return [e for e in self.eventos if tipo in (None, "Todos") or e["tipo"] == tipo]


class _DirectorioFalso:
    def __init__(self, personal: list[PersonalActivo], perfiles: dict[uuid.UUID, PerfilPersona] | None = None) -> None:
        self._personal = personal
        self._perfiles = perfiles or {}
        self.resumen = ResumenCuentasDirectorio(activas=10, pendientes=4, bloqueadas=1)

    def perfil_de_usuario(self, sesion: Any, usuario_id: uuid.UUID) -> PerfilPersona | None:
        return self._perfiles.get(usuario_id)

    def estudiantes_de_apoderado(self, sesion: Any, apoderado_id: uuid.UUID) -> set[uuid.UUID]:
        return set()

    def listar_personal_activo(self, sesion: Any, cargos: tuple[str, ...] | None = None) -> list[PersonalActivo]:
        if cargos is None:
            return list(self._personal)
        return [p for p in self._personal if p.cargo in cargos]

    def resumen_estados_cuentas(self, sesion: Any) -> ResumenCuentasDirectorio:
        return self.resumen


class _OcupacionFalsa:
    def __init__(self, conteos: dict[uuid.UUID, int] | None = None) -> None:
        self.conteos = conteos or {}
        self.lotes_consultados: list[list[uuid.UUID]] = []

    def contar_en_seccion(self, sesion: Any, seccion_id: uuid.UUID) -> int:
        return self.conteos.get(seccion_id, 0)

    def contar_por_secciones(self, sesion: Any, seccion_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
        self.lotes_consultados.append(list(seccion_ids))
        return {sid: self.conteos.get(sid, 0) for sid in seccion_ids}


class _RepositorioInstitucionFalso:
    def __init__(self) -> None:
        self.anio = _AnioFake(
            id=uuid.uuid4(),
            anio=2026,
            fechaInicio=date(2026, 3, 9),
            fechaFin=date(2026, 12, 18),
            vigente=True,
        )
        self.trimestres: list[_TrimestreFake] = [
            _TrimestreFake(
                id=uuid.uuid4(),
                anioLectivoId=self.anio.id,
                numero=1,
                nombre="I Trimestre",
                fechaInicio=date(2026, 3, 9),
                fechaFin=date(2026, 5, 29),
                estado="cerrado",
                libretaPublicada=True,
                libretaPublicadaEn=datetime(2026, 6, 5, 15, 0, tzinfo=UTC),
                version=1,
            ),
            _TrimestreFake(
                id=uuid.uuid4(),
                anioLectivoId=self.anio.id,
                numero=2,
                nombre="II Trimestre",
                fechaInicio=date(2026, 6, 1),
                fechaFin=date(2026, 8, 28),
                estado="cerrado",
                libretaPublicada=True,
                libretaPublicadaEn=datetime(2026, 9, 11, 15, 0, tzinfo=UTC),
                version=1,
            ),
            _TrimestreFake(
                id=uuid.uuid4(),
                anioLectivoId=self.anio.id,
                numero=3,
                nombre="III Trimestre",
                fechaInicio=date(2026, 9, 14),
                fechaFin=date(2026, 12, 18),
                estado="enEvaluacion",
                libretaPublicada=False,
                version=1,
            ),
        ]
        self.secciones: list[_SeccionFake] = []
        self.asignaturas: list[_AsignaturaFake] = []
        self.competencias: list[_CompetenciaFake] = []
        self.asignaciones: list[_AsignacionFake] = []
        self.solicitudes: list[_SolicitudFake] = []
        self.simular_conflicto_concurrente = False
        self.anios_registrados: list[_AnioFake] = [self.anio]
        self.simular_anio_concurrente = False

    def obtener_anio_vigente(self) -> _AnioFake | None:
        return self.anio

    def listar_anios_lectivos(self) -> list[int]:
        return sorted(a.anio for a in self.anios_registrados)

    def desmarcar_anio_vigente(self) -> None:
        for anio in self.anios_registrados:
            anio.vigente = False

    def crear_anio_lectivo(self, *, anio: int, fecha_inicio: date, fecha_fin: date) -> _AnioFake | None:
        if self.simular_anio_concurrente:
            return None
        nuevo = _AnioFake(id=uuid.uuid4(), anio=anio, fechaInicio=fecha_inicio, fechaFin=fecha_fin, vigente=True)
        self.anios_registrados.append(nuevo)
        self.anio = nuevo
        return nuevo

    def crear_trimestres(self, anio_lectivo_id: uuid.UUID, trimestres: list[dict[str, Any]]) -> list[_TrimestreFake]:
        creados = [
            _TrimestreFake(id=uuid.uuid4(), anioLectivoId=anio_lectivo_id, estado="aperturado", **datos)
            for datos in trimestres
        ]
        self.trimestres.extend(creados)
        return creados

    def listar_trimestres(self, anio_lectivo_id: uuid.UUID) -> list[_TrimestreFake]:
        return sorted([t for t in self.trimestres if t.anioLectivoId == anio_lectivo_id], key=lambda t: t.numero)

    def obtener_trimestre_por_numero(self, anio_lectivo_id: uuid.UUID, numero: int) -> _TrimestreFake | None:
        return next(
            (t for t in self.trimestres if t.anioLectivoId == anio_lectivo_id and t.numero == numero),
            None,
        )

    def actualizar_trimestre_optimista(
        self,
        trimestre_id: uuid.UUID,
        version_esperada: int,
        **campos: Any,
    ) -> _TrimestreFake | None:
        if self.simular_conflicto_concurrente:
            return None
        t = next((item for item in self.trimestres if item.id == trimestre_id), None)
        if t is None or t.version != version_esperada:
            return None
        for clave, valor in campos.items():
            setattr(t, clave, valor)
        t.version += 1
        return t

    def listar_solicitudes(self) -> list[_SolicitudFake]:
        return sorted(self.solicitudes, key=lambda s: (s.atendida, -s.creadoEn.timestamp()))

    def obtener_solicitud(self, solicitud_id: uuid.UUID) -> _SolicitudFake | None:
        return next((s for s in self.solicitudes if s.id == solicitud_id), None)

    def marcar_solicitud_atendida(
        self,
        solicitud_id: uuid.UUID,
        *,
        atendida_por_id: uuid.UUID,
        atendida_en: datetime,
    ) -> _SolicitudFake | None:
        s = self.obtener_solicitud(solicitud_id)
        if s is None:
            return None
        s.atendida = True
        s.leida = False
        s.atendidaEn = atendida_en
        s.atendidaPorId = atendida_por_id
        return s

    def listar_secciones(
        self,
        anio_lectivo_id: uuid.UUID,
        *,
        nivel: str | None = None,
        grado: int | None = None,
    ) -> list[_SeccionFake]:
        res = [
            s
            for s in self.secciones
            if s.anioLectivoId == anio_lectivo_id
            and (nivel is None or s.nivel == nivel)
            and (grado is None or s.grado == grado)
        ]
        return sorted(res, key=lambda s: (s.nivel, s.grado, s.letra))

    def obtener_seccion(self, seccion_id: uuid.UUID) -> _SeccionFake | None:
        return next((s for s in self.secciones if s.id == seccion_id), None)

    def obtener_secciones_por_ids(self, seccion_ids: list[uuid.UUID]) -> list[_SeccionFake]:
        ids = set(seccion_ids)
        return [s for s in self.secciones if s.id in ids]

    def crear_seccion(
        self,
        *,
        anio_lectivo_id: uuid.UUID,
        nivel: str,
        grado: int,
        letra: str,
        tutor_id: uuid.UUID | None,
        auxiliar_id: uuid.UUID | None,
    ) -> _SeccionFake:
        nueva = _SeccionFake(
            id=uuid.uuid4(),
            anioLectivoId=anio_lectivo_id,
            nivel=nivel,
            grado=grado,
            letra=letra,
            tutorId=tutor_id,
            auxiliarId=auxiliar_id,
        )
        self.secciones.append(nueva)
        return nueva

    def actualizar_seccion(self, seccion_id: uuid.UUID, **campos: Any) -> _SeccionFake | None:
        sec = self.obtener_seccion(seccion_id)
        if sec is None:
            return None
        for k, v in campos.items():
            setattr(sec, k, v)
        return sec

    def eliminar_asignaciones_de_seccion(self, seccion_id: uuid.UUID) -> int:
        antes = len(self.asignaciones)
        self.asignaciones = [a for a in self.asignaciones if a.seccionId != seccion_id]
        return antes - len(self.asignaciones)

    def eliminar_seccion(self, seccion_id: uuid.UUID) -> bool:
        sec = self.obtener_seccion(seccion_id)
        if sec is None:
            return False
        self.asignaciones = [a for a in self.asignaciones if a.seccionId != seccion_id]
        self.secciones.remove(sec)
        return True

    def listar_asignaturas(self, *, nivel: str | None = None, solo_activas: bool = False) -> list[_AsignaturaFake]:
        res = [a for a in self.asignaturas if (nivel is None or a.nivel == nivel) and (a.activa or not solo_activas)]
        return sorted(res, key=lambda a: a.nombre)

    def actualizar_asignatura(self, asignatura_id: uuid.UUID, **campos: Any) -> _AsignaturaFake | None:
        asignatura = self.obtener_asignatura_por_id(asignatura_id)
        if asignatura is not None:
            for clave, valor in campos.items():
                setattr(asignatura, clave, valor)
        return asignatura

    def listar_secciones_con_asignacion(
        self, anio_lectivo_id: uuid.UUID, asignatura_id: uuid.UUID
    ) -> list[_SeccionFake]:
        ids = {
            a.seccionId
            for a in self.asignaciones
            if a.asignaturaId == asignatura_id and (a.titularId is not None or a.suplenteId is not None)
        }
        return [s for s in self.secciones if s.id in ids and s.anioLectivoId == anio_lectivo_id]

    def actualizar_fechas_anio(self, anio_lectivo_id: uuid.UUID, **campos: Any) -> None:
        anio = next(a for a in self.anios_registrados if a.id == anio_lectivo_id)
        for clave, valor in campos.items():
            setattr(anio, clave, valor)

    def obtener_asignatura_por_nombre_y_nivel(self, nombre: str, nivel: str) -> _AsignaturaFake | None:
        return next((a for a in self.asignaturas if a.nombre == nombre and a.nivel == nivel), None)

    def obtener_asignatura_por_id(self, asignatura_id: uuid.UUID) -> _AsignaturaFake | None:
        return next((a for a in self.asignaturas if a.id == asignatura_id), None)

    def listar_competencias(
        self,
        *,
        asignatura_ids: list[uuid.UUID] | None = None,
        solo_transversales: bool = False,
    ) -> list[_CompetenciaFake]:
        if solo_transversales:
            res = [c for c in self.competencias if c.esTransversal or c.asignaturaId is None]
        elif asignatura_ids is not None:
            ids = set(asignatura_ids)
            res = [c for c in self.competencias if c.asignaturaId in ids]
        else:
            res = list(self.competencias)
        return sorted(res, key=lambda c: (c.orden, c.codigo))

    def listar_asignaciones_seccion(self, seccion_id: uuid.UUID) -> list[_AsignacionFake]:
        return [a for a in self.asignaciones if a.seccionId == seccion_id]

    def obtener_asignacion(self, seccion_id: uuid.UUID, asignatura_id: uuid.UUID) -> _AsignacionFake | None:
        return next(
            (a for a in self.asignaciones if a.seccionId == seccion_id and a.asignaturaId == asignatura_id),
            None,
        )

    def guardar_asignacion(
        self,
        *,
        seccion_id: uuid.UUID,
        asignatura_id: uuid.UUID,
        titular_id: uuid.UUID | None,
        suplente_id: uuid.UUID | None,
    ) -> _AsignacionFake:
        existente = self.obtener_asignacion(seccion_id, asignatura_id)
        if existente is not None:
            existente.titularId = titular_id
            existente.suplenteId = suplente_id
            return existente
        nueva = _AsignacionFake(
            id=uuid.uuid4(),
            seccionId=seccion_id,
            asignaturaId=asignatura_id,
            titularId=titular_id,
            suplenteId=suplente_id,
        )
        self.asignaciones.append(nueva)
        return nueva

    def secciones_de_personal(self, anio_lectivo_id: uuid.UUID, personal_id: uuid.UUID) -> list[_SeccionFake]:
        ids_asig = {
            a.seccionId
            for a in self.asignaciones
            if a.titularId == personal_id or a.suplenteId == personal_id
        }
        res = [
            s
            for s in self.secciones
            if s.anioLectivoId == anio_lectivo_id and (s.tutorId == personal_id or s.id in ids_asig)
        ]
        return sorted(res, key=lambda s: (s.nivel, s.grado, s.letra))


def _actor(rol: str = "administrador") -> UsuarioAutenticado:
    return UsuarioAutenticado(
        id=uuid.uuid4(),
        rol=rol,
        documento="10456723",
        version_sesion=0,
        inicio_sesion=datetime(2026, 11, 12, 8, 0, tzinfo=UTC),
        csrf="csrf-prueba",
    )


def _construir_entorno():
    repo = _RepositorioInstitucionFalso()
    docente_1 = PersonalActivo(uuid.uuid4(), uuid.uuid4(), "Prof. Julio Gamboa Rojas", "docente", "41257836")
    docente_2 = PersonalActivo(uuid.uuid4(), uuid.uuid4(), "Prof. Miriam Huamaní Torres", "docente", "42257837")
    docente_3 = PersonalActivo(uuid.uuid4(), uuid.uuid4(), "Prof. Lucía Tineo Prado", "docente", "43257838")
    auxiliar_1 = PersonalActivo(uuid.uuid4(), uuid.uuid4(), "Sr. Héctor Palomino Ayala", "auxiliar", "44257839")
    auxiliar_2 = PersonalActivo(uuid.uuid4(), uuid.uuid4(), "Sra. Elena Rojas Najarro", "auxiliar", "45257840")

    admin = _actor("administrador")
    direccion = _actor("direccion")
    perfiles = {
        admin.id: PerfilPersona(persona_id=uuid.uuid4(), nombres="Marco", apellidos="Ayala Sulca"),
        direccion.id: PerfilPersona(persona_id=uuid.uuid4(), nombres="Gloria", apellidos="Mendoza Yupanqui"),
    }
    directorio = _DirectorioFalso(
        [docente_1, docente_2, docente_3, auxiliar_1, auxiliar_2],
        perfiles=perfiles,
    )
    ocupacion = _OcupacionFalsa()
    repo_aud = _RepoAuditoriaFalso()
    auditoria = ServicioAuditoria(repo_aud)
    servicio = ServicioInstitucion(
        repo,
        sesion=None,
        auditoria=auditoria,
        directorio=directorio,
        ocupacion=ocupacion,
        reloj=lambda: datetime(2026, 11, 12, 13, 0, tzinfo=UTC),
    )
    return {
        "servicio": servicio,
        "repo": repo,
        "repo_aud": repo_aud,
        "directorio": directorio,
        "ocupacion": ocupacion,
        "admin": admin,
        "direccion": direccion,
        "docente_1": docente_1,
        "docente_2": docente_2,
        "docente_3": docente_3,
        "auxiliar_1": auxiliar_1,
        "auxiliar_2": auxiliar_2,
    }


def test_tablero_admin_agrega_solicitudes_resumen_trimestre_y_avance_sin_fabricar_notas() -> None:
    ctx = _construir_entorno()
    repo = ctx["repo"]
    sec_a = repo.crear_seccion(
        anio_lectivo_id=repo.anio.id,
        nivel="secundaria",
        grado=3,
        letra="A",
        tutor_id=ctx["docente_1"].personal_id,
        auxiliar_id=ctx["auxiliar_1"].personal_id,
    )
    sec_b = repo.crear_seccion(
        anio_lectivo_id=repo.anio.id,
        nivel="secundaria",
        grado=3,
        letra="B",
        tutor_id=ctx["docente_3"].personal_id,
        auxiliar_id=ctx["auxiliar_2"].personal_id,
    )
    sol_antigua_pend = _SolicitudFake(
        id=uuid.uuid4(),
        tipo="cuenta",
        remitenteId=None,
        remitenteNombre="Secretaría Académica",
        asunto="Restablecer contraseña",
        detalle="Detalle 1",
        rutaDestino="/cuentas",
        creadoEn=datetime(2026, 11, 10, 10, 0, tzinfo=UTC),
        atendida=False,
    )
    sol_nueva_pend = _SolicitudFake(
        id=uuid.uuid4(),
        tipo="reapertura",
        remitenteId=None,
        remitenteNombre="Dirección",
        asunto="Reabrir II Trimestre",
        detalle="Detalle 2",
        rutaDestino="/trimestres",
        creadoEn=datetime(2026, 11, 12, 11, 0, tzinfo=UTC),
        atendida=False,
    )
    sol_atendida = _SolicitudFake(
        id=uuid.uuid4(),
        tipo="catalogo",
        remitenteId=None,
        remitenteNombre="Secretaría",
        asunto="Atendida antes",
        detalle="Detalle 3",
        rutaDestino="/catalogo",
        creadoEn=datetime(2026, 11, 12, 12, 0, tzinfo=UTC),
        atendida=True,
        leida=False,
    )
    repo.solicitudes.extend([sol_antigua_pend, sol_atendida, sol_nueva_pend])

    tablero = ctx["servicio"].obtener_tablero_admin(ctx["admin"])

    assert tablero.anio_lectivo == 2026
    assert tablero.kpis.solicitudes_pendientes == 2
    assert tablero.kpis.cuentas_sin_activar == 4
    assert tablero.kpis.secciones_con_cierre == 0
    assert tablero.kpis.total_secciones_seguimiento == 2
    assert [s.id for s in tablero.solicitudes] == [
        str(sol_nueva_pend.id),
        str(sol_antigua_pend.id),
        str(sol_atendida.id),
    ]
    assert tablero.trimestre_actual.id == 3
    assert tablero.trimestre_actual.estado == "En Evaluación"
    assert [a.porcentaje for a in tablero.avance_secciones] == [0, 0]
    assert {a.seccion for a in tablero.avance_secciones} == {"3.° A", "3.° B"}
    assert (
        tablero.resumen_cuentas.activas,
        tablero.resumen_cuentas.pendientes,
        tablero.resumen_cuentas.bloqueadas,
    ) == (10, 4, 1)

    # Cuando todos los trimestres están Cerrados, avance_secciones reporta 100
    repo.trimestres[2].estado = "cerrado"
    tablero_cerrado = ctx["servicio"].obtener_tablero_admin(ctx["admin"])
    assert tablero_cerrado.kpis.secciones_con_cierre == 2
    assert [a.porcentaje for a in tablero_cerrado.avance_secciones] == [100, 100]
    del sec_a, sec_b


def test_atender_solicitud_actualiza_campos_y_falla_404_si_no_existe() -> None:
    ctx = _construir_entorno()
    sol = _SolicitudFake(
        id=uuid.uuid4(),
        tipo="asignacion",
        remitenteId=None,
        remitenteNombre="Dirección",
        asunto="Licencia docente",
        detalle="Asignar suplente",
        rutaDestino=None,
        creadoEn=datetime(2026, 11, 12, 9, 0, tzinfo=UTC),
        leida=False,
        atendida=False,
    )
    ctx["repo"].solicitudes.append(sol)

    salida = ctx["servicio"].atender_solicitud(ctx["admin"], sol.id, ip="181.65.22.14")

    assert salida.atendida is True
    assert salida.no_leida is False
    assert sol.atendida is True
    assert sol.leida is False
    assert sol.atendidaPorId == ctx["admin"].id
    assert sol.atendidaEn == datetime(2026, 11, 12, 13, 0, tzinfo=UTC)

    with pytest.raises(RecursoInstitucionNoEncontradoError):
        ctx["servicio"].atender_solicitud(ctx["admin"], uuid.uuid4(), ip="181.65.22.14")


def test_transicion_trimestre_maneja_version_optimista_409_permisos_y_auditoria() -> None:
    ctx = _construir_entorno()
    servicio = ctx["servicio"]

    # Dirección rechazada con 403 en transición regular
    with pytest.raises(PermisoInstitucionDenegadoError):
        servicio.ejecutar_transicion_trimestre(
            ctx["direccion"],
            3,
            TransicionTrimestreIn(accion="cierre_preliminar"),
            ip="181.65.22.11",
        )

    # Versión obsoleta -> 409 sin auditar
    with pytest.raises(ConflictoVersionTrimestreError):
        servicio.ejecutar_transicion_trimestre(
            ctx["admin"],
            3,
            TransicionTrimestreIn(accion="cierre_preliminar", version=99),
            ip="181.65.22.14",
        )
    assert ctx["repo_aud"].eventos == []

    # Conflicto concurrente en UPDATE SQL (0 filas afectadas) -> 409 sin auditar
    ctx["repo"].simular_conflicto_concurrente = True
    with pytest.raises(ConflictoVersionTrimestreError):
        servicio.ejecutar_transicion_trimestre(
            ctx["admin"],
            3,
            TransicionTrimestreIn(accion="cierre_preliminar", version=1),
            ip="181.65.22.14",
        )
    assert ctx["repo_aud"].eventos == []
    ctx["repo"].simular_conflicto_concurrente = False

    # Transición válida con incremento optimista de version
    t_pre = servicio.ejecutar_transicion_trimestre(
        ctx["admin"],
        3,
        TransicionTrimestreIn(accion="cierre_preliminar", version=1),
        ip="181.65.22.14",
    )
    assert t_pre.estado == "Cierre Preliminar"
    assert t_pre.version == 2
    assert ctx["repo_aud"].eventos[0]["tipo"] == "Estado"
    assert ctx["repo_aud"].eventos[0]["usuario_nombre"] == "Marco Ayala Sulca"
    assert ctx["repo_aud"].eventos[0]["rol"] == "Administrador"

    # Dirección sí puede reabrir trimestre II cerrado
    reabierto = servicio.ejecutar_transicion_trimestre(
        ctx["direccion"],
        2,
        TransicionTrimestreIn(
            accion="reabrir",
            motivo="Corrección del nivel de 2 estudiantes en Matemática",
            acta_emitida_siagie=True,
            documento_ugel="Oficio N.° 0345-2026-UGEL-HGA",
            version=1,
        ),
        ip="181.65.22.11",
    )
    assert reabierto.estado == "Cierre Preliminar"
    assert reabierto.reabierto is True
    assert reabierto.libreta_publicada is False
    assert reabierto.version == 2
    ev = ctx["repo_aud"].eventos[0]
    assert ev["tipo"] == "Reapertura"
    assert ev["rol"] == "Dirección"
    assert "Oficio N.° 0345-2026-UGEL-HGA" in ev["entidad"]
    assert ev["valor_anterior"] == {"texto": "Cerrado"}
    assert ev["valor_nuevo"] == {"texto": "Cierre Preliminar"}


def test_publicar_libreta_permite_direccion_y_admin_con_bloqueo_optimista() -> None:
    ctx = _construir_entorno()
    servicio = ctx["servicio"]
    # Dejar trimestre 2 cerrado pero sin libreta publicada
    ctx["repo"].trimestres[1].libretaPublicada = False

    with pytest.raises(PermisoInstitucionDenegadoError):
        servicio.publicar_libreta_trimestre(_actor("docente"), 2, ip="181.65.22.14")

    with pytest.raises(ConflictoVersionTrimestreError):
        servicio.publicar_libreta_trimestre(ctx["direccion"], 2, version=5, ip="181.65.22.11")

    publicada = servicio.publicar_libreta_trimestre(ctx["direccion"], 2, version=1, ip="181.65.22.11")
    assert publicada.libreta_publicada is True
    assert publicada.version == 2
    ev = ctx["repo_aud"].eventos[0]
    assert ev["tipo"] == "Libreta"
    assert ev["valor_anterior"] == {"texto": "No publicada"}
    assert ev["valor_nuevo"] == {"texto": "Publicada"}
    assert ev["rol"] == "Dirección"

    with pytest.raises(TransicionTrimestreInvalidaError):
        servicio.publicar_libreta_trimestre(ctx["admin"], 2, ip="181.65.22.14")


def test_secciones_crud_conteo_por_lote_bloqueo_ocupacion_y_auditoria() -> None:
    ctx = _construir_entorno()
    servicio = ctx["servicio"]

    creada = servicio.crear_seccion(
        ctx["admin"],
        SeccionCreateIn(
            nivel="Secundaria",
            grado=1,
            letra="a",
            tutor_id=str(ctx["docente_1"].personal_id),
            auxiliar_id=str(ctx["auxiliar_1"].personal_id),
        ),
        ip="181.65.22.14",
    )
    sec_uuid = uuid.UUID(creada.id)
    assert creada.letra == "A"
    assert creada.nombre == "1.° A"
    assert creada.tutor_id == str(ctx["docente_1"].personal_id)
    assert creada.auxiliar_id == str(ctx["auxiliar_1"].personal_id)
    assert ctx["repo_aud"].eventos[0]["tipo"] == "Asignación"
    assert "Creada" in ctx["repo_aud"].eventos[0]["valor_nuevo"]["texto"]

    # Duplicado -> 409
    with pytest.raises(SeccionDuplicadaError):
        servicio.crear_seccion(
            ctx["admin"],
            SeccionCreateIn(
                nivel="Secundaria",
                grado=1,
                letra="A",
                tutor_id=str(ctx["docente_1"].personal_id),
                auxiliar_id=str(ctx["auxiliar_1"].personal_id),
            ),
            ip="181.65.22.14",
        )

    # Personal inexistente -> 422
    with pytest.raises(DatosCatalogoInvalidosError):
        servicio.crear_seccion(
            ctx["admin"],
            SeccionCreateIn(
                nivel="Secundaria",
                grado=1,
                letra="B",
                tutor_id=str(uuid.uuid4()),
                auxiliar_id=str(ctx["auxiliar_1"].personal_id),
            ),
            ip="181.65.22.14",
        )

    # Listar consulta conteo por lote
    ctx["ocupacion"].conteos[sec_uuid] = 22
    lista = servicio.listar_secciones("Secundaria", 1)
    assert lista.secciones[0].cantidad_estudiantes == 22
    assert "A" not in lista.letras_disponibles
    assert "B" in lista.letras_disponibles
    assert ctx["ocupacion"].lotes_consultados[-1] == [sec_uuid]

    # Actualizar tutor y auxiliar audita ambos cambios con nombres resueltos
    actualizada = servicio.actualizar_seccion(
        ctx["admin"],
        sec_uuid,
        SeccionUpdateIn(
            tutor_id=str(ctx["docente_3"].personal_id),
            auxiliar_id=str(ctx["auxiliar_2"].personal_id),
        ),
        ip="181.65.22.14",
    )
    assert actualizada.tutor == "Prof. Lucía Tineo Prado"
    assert actualizada.auxiliar == "Sra. Elena Rojas Najarro"
    assert actualizada.tutor_id == str(ctx["docente_3"].personal_id)
    assert actualizada.auxiliar_id == str(ctx["auxiliar_2"].personal_id)
    assert ctx["repo_aud"].eventos[0]["entidad"].startswith("Auxiliar")
    assert ctx["repo_aud"].eventos[0]["valor_nuevo"] == {"texto": "Sra. Elena Rojas Najarro"}
    assert ctx["repo_aud"].eventos[1]["entidad"].startswith("Tutor(a)")
    assert ctx["repo_aud"].eventos[1]["valor_nuevo"] == {"texto": "Prof. Lucía Tineo Prado"}

    # Bloqueo cuando ocupación > 0
    with pytest.raises(SeccionConEstudiantesError):
        servicio.eliminar_seccion(ctx["admin"], sec_uuid, ip="181.65.22.14")
    assert ctx["repo"].obtener_seccion(sec_uuid) is not None

    # Permitido cuando ocupación == 0
    ctx["ocupacion"].conteos[sec_uuid] = 0
    eliminada = servicio.eliminar_seccion(ctx["admin"], sec_uuid, ip="181.65.22.14")
    assert eliminada.eliminada is True
    assert ctx["repo"].obtener_seccion(sec_uuid) is None
    assert ctx["repo_aud"].eventos[0]["valor_nuevo"] == {"texto": "Eliminada"}


def test_catalogo_asignaturas_asignaciones_docentes_y_consultas_para_matriculas() -> None:
    ctx = _construir_entorno()
    repo = ctx["repo"]
    servicio = ctx["servicio"]

    asig_ccss = _AsignaturaFake(id=uuid.uuid4(), nombre="Ciencias Sociales", nivel="secundaria")
    asig_mat = _AsignaturaFake(id=uuid.uuid4(), nombre="Matemática", nivel="secundaria")
    repo.asignaturas.extend([asig_ccss, asig_mat])
    repo.competencias.extend(
        [
            _CompetenciaFake(id=uuid.uuid4(), asignaturaId=asig_mat.id, codigo="C2", nombre="Regularidad", orden=2),
            _CompetenciaFake(id=uuid.uuid4(), asignaturaId=asig_mat.id, codigo="C1", nombre="Cantidad", orden=1),
            _CompetenciaFake(
                id=uuid.uuid4(), asignaturaId=None, codigo="C2", nombre="Autonomía", esTransversal=True, orden=2
            ),
            _CompetenciaFake(
                id=uuid.uuid4(), asignaturaId=None, codigo="C1", nombre="Entornos TIC", esTransversal=True, orden=1
            ),
        ]
    )

    cat_sec = servicio.listar_catalogo_asignaturas("Secundaria")
    mat_out = next(a for a in cat_sec.asignaturas if a.nombre == "Matemática")
    assert [c.codigo for c in mat_out.competencias] == ["C1", "C2"]

    cat_trans = servicio.listar_catalogo_asignaturas("Transversales")
    assert len(cat_trans.asignaturas) == 1
    assert [c.codigo for c in cat_trans.asignaturas[0].competencias] == ["C1", "C2"]

    sec = repo.crear_seccion(
        anio_lectivo_id=repo.anio.id,
        nivel="secundaria",
        grado=2,
        letra="A",
        tutor_id=ctx["docente_2"].personal_id,
        auxiliar_id=ctx["auxiliar_1"].personal_id,
    )
    repo.guardar_asignacion(
        seccion_id=sec.id,
        asignatura_id=asig_ccss.id,
        titular_id=ctx["docente_2"].personal_id,
        suplente_id=None,
    )

    listado = servicio.listar_asignaciones(sec.id)
    ccss = next(a for a in listado.asignaciones if a.asignatura == "Ciencias Sociales")
    assert "licencia" in (ccss.alerta or "").lower()
    assert listado.alertas_pendientes >= 1

    actualizada = servicio.actualizar_asignacion(
        ctx["admin"],
        AsignacionDocenteUpdateIn(
            seccion_id=str(sec.id),
            asignatura="Ciencias Sociales",
            suplente_id=str(ctx["docente_3"].personal_id),
        ),
        ip="181.65.22.14",
    )
    assert actualizada.suplente == "Prof. Lucía Tineo Prado"
    assert actualizada.suplente_id == str(ctx["docente_3"].personal_id)
    assert actualizada.alerta is None
    assert ctx["repo_aud"].eventos[0]["valor_nuevo"] == {"texto": "Prof. Lucía Tineo Prado"}

    # Consultas consumidas por matriculas.service
    assert servicio.obtener_anio_vigente().anio == 2026
    info = servicio.obtener_info_seccion(sec.id)
    assert isinstance(info, InfoSeccion)
    assert info.nombre == "2.° A"
    assert info.nivel == "Secundaria"
    assert info.tutor_nombre == "Prof. Miriam Huamaní Torres"
    assert len(servicio.listar_info_secciones_grado(repo.anio.id, "Secundaria", 2)) == 1
    por_ids = servicio.obtener_info_secciones_por_ids([sec.id])
    assert por_ids[sec.id].nombre == "2.° A"
    assert servicio.secciones_de_docente(ctx["docente_3"].personal_id) == ["2.° A"]


def _datos_apertura(anio: int = 2027) -> AnioLectivoCreateIn:
    return AnioLectivoCreateIn.model_validate(
        {
            "anio": anio,
            "trimestres": [
                {"numero": 1, "fecha_inicio": f"{anio}-03-01", "fecha_fin": f"{anio}-05-28"},
                {"numero": 2, "fecha_inicio": f"{anio}-06-07", "fecha_fin": f"{anio}-09-10"},
                {"numero": 3, "fecha_inicio": f"{anio}-09-20", "fecha_fin": f"{anio}-12-17"},
            ],
        }
    )


def _cerrar_trimestres(repo: _RepositorioInstitucionFalso) -> None:
    for trimestre in repo.trimestres:
        trimestre.estado = "cerrado"


def test_abrir_anio_crea_anio_vigente_y_tres_trimestres_aperturados() -> None:
    entorno = _construir_entorno()
    repo, servicio = entorno["repo"], entorno["servicio"]
    _cerrar_trimestres(repo)
    anterior = repo.anio

    resultado = servicio.abrir_anio_lectivo(entorno["admin"], _datos_apertura(2027), ip="10.0.0.5")

    assert resultado.anio_lectivo == 2027
    assert [(t.id, t.nombre, t.estado) for t in resultado.trimestres] == [
        (1, "I Trimestre", "Aperturado"),
        (2, "II Trimestre", "Aperturado"),
        (3, "III Trimestre", "Aperturado"),
    ]
    assert anterior.vigente is False
    assert repo.anio.anio == 2027 and repo.anio.vigente is True
    assert repo.anio.fechaInicio == date(2027, 3, 1) and repo.anio.fechaFin == date(2027, 12, 17)


def test_abrir_anio_registra_auditoria_de_estado() -> None:
    entorno = _construir_entorno()
    _cerrar_trimestres(entorno["repo"])

    entorno["servicio"].abrir_anio_lectivo(entorno["admin"], _datos_apertura(2027), ip="190.235.10.4")

    eventos = entorno["repo_aud"].eventos
    assert len(eventos) == 1
    evento = eventos[0]
    assert evento["tipo"] == "Estado"
    assert evento["entidad"] == "Año lectivo 2027"
    assert evento["valor_anterior"] is None  # la bitácora lo muestra como «—»
    assert evento["valor_nuevo"] == {"texto": "Aperturado con 3 trimestres"}
    assert evento["ip_origen"] == "190.235.10.4"
    assert evento["usuario_nombre"] == "Marco Ayala Sulca"
    assert evento["usuario_id"] == entorno["admin"].id
    assert evento["rol"] == "Administrador"


def test_abrir_anio_en_base_sin_anios() -> None:
    entorno = _construir_entorno()
    repo = entorno["repo"]
    repo.anio = None
    repo.anios_registrados = []
    repo.trimestres = []

    resultado = entorno["servicio"].abrir_anio_lectivo(entorno["admin"], _datos_apertura(2026), ip="10.0.0.5")

    assert resultado.anio_lectivo == 2026
    assert len(resultado.trimestres) == 3


@pytest.mark.parametrize(
    ("anio", "cerrar", "error"),
    [
        (2027, False, TransicionTrimestreInvalidaError),
        (2026, True, AnioLectivoDuplicadoError),
        (2025, True, DatosCatalogoInvalidosError),
    ],
)
def test_abrir_anio_propaga_errores_de_reglas_sin_auditar(anio: int, cerrar: bool, error: type) -> None:
    entorno = _construir_entorno()
    repo = entorno["repo"]
    if cerrar:
        _cerrar_trimestres(repo)
    anterior = repo.anio

    with pytest.raises(error):
        entorno["servicio"].abrir_anio_lectivo(entorno["admin"], _datos_apertura(anio), ip="10.0.0.5")

    assert entorno["repo_aud"].eventos == []
    assert anterior.vigente is True
    assert repo.listar_anios_lectivos() == [2026]


def test_abrir_anio_rechaza_fechas_invalidas_sin_crear() -> None:
    entorno = _construir_entorno()
    _cerrar_trimestres(entorno["repo"])
    datos = _datos_apertura(2027)
    datos.trimestres[1].fecha_inicio = date(2027, 5, 1)

    with pytest.raises(DatosCatalogoInvalidosError, match="II Trimestre"):
        entorno["servicio"].abrir_anio_lectivo(entorno["admin"], datos, ip="10.0.0.5")
    assert entorno["repo"].listar_anios_lectivos() == [2026]


def test_abrir_anio_concurrente_responde_conflicto() -> None:
    entorno = _construir_entorno()
    _cerrar_trimestres(entorno["repo"])
    entorno["repo"].simular_anio_concurrente = True

    with pytest.raises(AnioLectivoDuplicadoError):
        entorno["servicio"].abrir_anio_lectivo(entorno["admin"], _datos_apertura(2027), ip="10.0.0.5")
    assert entorno["repo_aud"].eventos == []


def test_abrir_anio_solo_administrador() -> None:
    entorno = _construir_entorno()
    _cerrar_trimestres(entorno["repo"])
    with pytest.raises(PermisoInstitucionDenegadoError):
        entorno["servicio"].abrir_anio_lectivo(entorno["direccion"], _datos_apertura(2027), ip="10.0.0.5")


def _aperturar_todos(repo: _RepositorioInstitucionFalso) -> None:
    for trimestre in repo.trimestres:
        trimestre.estado = "aperturado"


def test_actualizar_fechas_trimestre_guarda_incrementa_version_y_audita() -> None:
    entorno = _construir_entorno()
    repo = entorno["repo"]
    _aperturar_todos(repo)
    datos = FechasTrimestreIn(fecha_inicio=date(2026, 6, 1), fecha_fin=date(2026, 9, 4), version=1)

    resultado = entorno["servicio"].actualizar_fechas_trimestre(entorno["admin"], 2, datos, ip="190.235.10.4")

    assert resultado.version == 2
    assert repo.trimestres[1].fechaFin == date(2026, 9, 4)
    evento = entorno["repo_aud"].eventos[0]
    assert evento["tipo"] == "Estado"
    assert evento["entidad"] == "II Trimestre 2026"
    assert evento["valor_anterior"] == {"texto": "2026-06-01 – 2026-08-28"}
    assert evento["valor_nuevo"] == {"texto": "2026-06-01 – 2026-09-04"}


def test_actualizar_fechas_del_primero_y_ultimo_ajusta_el_anio() -> None:
    entorno = _construir_entorno()
    repo = entorno["repo"]
    _aperturar_todos(repo)
    servicio = entorno["servicio"]

    servicio.actualizar_fechas_trimestre(
        entorno["admin"],
        1,
        FechasTrimestreIn(fecha_inicio=date(2026, 3, 2), fecha_fin=date(2026, 5, 29), version=1),
        ip="190.235.10.4",
    )
    servicio.actualizar_fechas_trimestre(
        entorno["admin"],
        3,
        FechasTrimestreIn(fecha_inicio=date(2026, 9, 14), fecha_fin=date(2026, 12, 23), version=1),
        ip="190.235.10.4",
    )

    assert repo.anio.fechaInicio == date(2026, 3, 2)
    assert repo.anio.fechaFin == date(2026, 12, 23)


def test_actualizar_fechas_rechaza_version_desactualizada() -> None:
    entorno = _construir_entorno()
    _aperturar_todos(entorno["repo"])
    datos = FechasTrimestreIn(fecha_inicio=date(2026, 6, 1), fecha_fin=date(2026, 9, 4), version=5)
    with pytest.raises(ConflictoVersionTrimestreError):
        entorno["servicio"].actualizar_fechas_trimestre(entorno["admin"], 2, datos, ip="190.235.10.4")
    assert entorno["repo_aud"].eventos == []


def test_actualizar_fechas_rechaza_trimestre_no_aperturado() -> None:
    entorno = _construir_entorno()
    datos = FechasTrimestreIn(fecha_inicio=date(2026, 3, 9), fecha_fin=date(2026, 5, 30), version=1)
    with pytest.raises(TransicionTrimestreInvalidaError):
        entorno["servicio"].actualizar_fechas_trimestre(entorno["admin"], 1, datos, ip="190.235.10.4")
    assert entorno["repo"].trimestres[0].fechaFin == date(2026, 5, 29)


def test_actualizar_fechas_rechaza_solapamiento_sin_auditar() -> None:
    entorno = _construir_entorno()
    _aperturar_todos(entorno["repo"])
    datos = FechasTrimestreIn(fecha_inicio=date(2026, 5, 20), fecha_fin=date(2026, 8, 28), version=1)
    with pytest.raises(DatosCatalogoInvalidosError):
        entorno["servicio"].actualizar_fechas_trimestre(entorno["admin"], 2, datos, ip="190.235.10.4")
    assert entorno["repo_aud"].eventos == []
    assert entorno["repo"].trimestres[1].version == 1


def test_actualizar_fechas_solo_administrador() -> None:
    entorno = _construir_entorno()
    _aperturar_todos(entorno["repo"])
    datos = FechasTrimestreIn(fecha_inicio=date(2026, 6, 1), fecha_fin=date(2026, 9, 4), version=1)
    with pytest.raises(PermisoInstitucionDenegadoError):
        entorno["servicio"].actualizar_fechas_trimestre(entorno["direccion"], 2, datos, ip="190.235.10.4")


def _area(repo: _RepositorioInstitucionFalso, nombre: str, *, activa: bool = True) -> _AsignaturaFake:
    asignatura = _AsignaturaFake(id=uuid.uuid4(), nombre=nombre, nivel="secundaria", activa=activa)
    repo.asignaturas.append(asignatura)
    return asignatura


def test_desactivar_area_sin_asignaciones_audita() -> None:
    entorno = _construir_entorno()
    ingles = _area(entorno["repo"], "Inglés como lengua extranjera")

    resultado = entorno["servicio"].cambiar_estado_asignatura(
        entorno["admin"], ingles.id, EstadoAsignaturaIn(activa=False), ip="190.235.10.4"
    )

    assert resultado.activa is False
    assert resultado.id == str(ingles.id)
    assert ingles.activa is False
    evento = entorno["repo_aud"].eventos[0]
    assert evento["tipo"] == "Estado"
    assert evento["entidad"] == "Inglés como lengua extranjera (Secundaria)"
    assert evento["valor_anterior"] == {"texto": "Activa"}
    assert evento["valor_nuevo"] == {"texto": "Inactiva"}


def test_desactivar_area_con_docentes_asignados_responde_conflicto() -> None:
    entorno = _construir_entorno()
    repo = entorno["repo"]
    matematica = _area(repo, "Matemática")
    seccion = _SeccionFake(id=uuid.uuid4(), anioLectivoId=repo.anio.id, nivel="secundaria", grado=1, letra="A")
    vacia = _SeccionFake(id=uuid.uuid4(), anioLectivoId=repo.anio.id, nivel="secundaria", grado=2, letra="B")
    repo.secciones.extend([seccion, vacia])
    repo.asignaciones.append(
        _AsignacionFake(
            id=uuid.uuid4(),
            seccionId=seccion.id,
            asignaturaId=matematica.id,
            titularId=entorno["docente_1"].personal_id,
        )
    )
    repo.asignaciones.append(_AsignacionFake(id=uuid.uuid4(), seccionId=vacia.id, asignaturaId=matematica.id))

    with pytest.raises(AreaConAsignacionesError, match=r"1\.° A") as error:
        entorno["servicio"].cambiar_estado_asignatura(
            entorno["admin"], matematica.id, EstadoAsignaturaIn(activa=False), ip="190.235.10.4"
        )
    assert "2.° B" not in str(error.value)
    assert matematica.activa is True
    assert entorno["repo_aud"].eventos == []


def test_reactivar_area_inactiva_audita() -> None:
    entorno = _construir_entorno()
    ingles = _area(entorno["repo"], "Inglés como lengua extranjera", activa=False)

    resultado = entorno["servicio"].cambiar_estado_asignatura(
        entorno["admin"], ingles.id, EstadoAsignaturaIn(activa=True), ip="190.235.10.4"
    )

    assert resultado.activa is True
    evento = entorno["repo_aud"].eventos[0]
    assert evento["valor_anterior"] == {"texto": "Inactiva"}
    assert evento["valor_nuevo"] == {"texto": "Activa"}


def test_cambiar_estado_area_valida_rol_y_existencia() -> None:
    entorno = _construir_entorno()
    ingles = _area(entorno["repo"], "Inglés como lengua extranjera")
    with pytest.raises(PermisoInstitucionDenegadoError):
        entorno["servicio"].cambiar_estado_asignatura(
            entorno["direccion"], ingles.id, EstadoAsignaturaIn(activa=False), ip="190.235.10.4"
        )
    with pytest.raises(RecursoInstitucionNoEncontradoError):
        entorno["servicio"].cambiar_estado_asignatura(
            entorno["admin"], uuid.uuid4(), EstadoAsignaturaIn(activa=False), ip="190.235.10.4"
        )


def test_obtener_anio_vigente_sin_anio_lanza_tipo_propio() -> None:
    entorno = _construir_entorno()
    entorno["repo"].anio = None
    with pytest.raises(SinAnioLectivoVigenteError):
        entorno["servicio"].obtener_anio_vigente()


def test_integridad_secciones_cargos_bloqueados_homonimos_sin_auditoria() -> None:
    ctx = _construir_entorno()
    servicio = ctx["servicio"]
    admin_personal = PersonalActivo(uuid.uuid4(), uuid.uuid4(), "Marco Ayala Sulca", "administrador", "10456723")
    doc_bloqueado = PersonalActivo(uuid.uuid4(), uuid.uuid4(), "Docente Bloqueado", "docente", "49991111", "bloqueada")
    doc_homonimo_1 = PersonalActivo(uuid.uuid4(), uuid.uuid4(), "Carlos Quispe Ramos", "docente", "41112222")
    doc_homonimo_2 = PersonalActivo(
        uuid.uuid4(), uuid.uuid4(), "Carlos Quispe Ramos", "docente", "48889999", "pendiente"
    )
    ctx["directorio"]._personal.extend([admin_personal, doc_bloqueado, doc_homonimo_1, doc_homonimo_2])

    # Auxiliar o administrador como tutor -> 422 sin auditar (A6, A7)
    for invalido_id in (
        str(ctx["auxiliar_1"].personal_id),
        str(admin_personal.personal_id),
        str(doc_bloqueado.personal_id),
        str(uuid.uuid4()),
        "Prof. Julio Gamboa Rojas",  # ya no se aceptan nombres
    ):
        with pytest.raises(DatosCatalogoInvalidosError):
            servicio.crear_seccion(
                ctx["admin"],
                SeccionCreateIn(
                    nivel="Secundaria",
                    grado=3,
                    letra="C",
                    tutor_id=invalido_id,
                    auxiliar_id=str(ctx["auxiliar_1"].personal_id),
                ),
                ip="181.65.22.14",
            )
    # Docente como auxiliar -> 422 sin auditar
    with pytest.raises(DatosCatalogoInvalidosError):
        servicio.crear_seccion(
            ctx["admin"],
            SeccionCreateIn(
                nivel="Secundaria",
                grado=3,
                letra="C",
                tutor_id=str(ctx["docente_1"].personal_id),
                auxiliar_id=str(ctx["docente_2"].personal_id),
            ),
            ip="181.65.22.14",
        )
    assert ctx["repo_aud"].eventos == []
    assert ctx["repo"].secciones == []

    # Homónimo 2 (pendiente) se resuelve exactamente por ID
    sec = servicio.crear_seccion(
        ctx["admin"],
        SeccionCreateIn(
            nivel="Secundaria",
            grado=3,
            letra="C",
            tutor_id=str(doc_homonimo_2.personal_id),
            auxiliar_id=str(ctx["auxiliar_1"].personal_id),
        ),
        ip="181.65.22.14",
    )
    assert sec.tutor_id == str(doc_homonimo_2.personal_id)
    assert sec.tutor == "Carlos Quispe Ramos"
    assert ctx["repo_aud"].eventos[0]["valor_nuevo"] == {"texto": "Creada · tutor(a) Carlos Quispe Ramos"}

    # Actualizar sección con tutor inválido o bloqueado -> 422 sin auditar ni modificar
    eventos_antes = len(ctx["repo_aud"].eventos)
    with pytest.raises(DatosCatalogoInvalidosError):
        servicio.actualizar_seccion(
            ctx["admin"],
            uuid.UUID(sec.id),
            SeccionUpdateIn(tutor_id=str(ctx["auxiliar_1"].personal_id)),
            ip="181.65.22.14",
        )
    with pytest.raises(DatosCatalogoInvalidosError):
        servicio.actualizar_seccion(
            ctx["admin"],
            uuid.UUID(sec.id),
            SeccionUpdateIn(tutor_id=str(doc_bloqueado.personal_id)),
            ip="181.65.22.14",
        )
    assert len(ctx["repo_aud"].eventos) == eventos_antes
    assert ctx["repo"].obtener_seccion(uuid.UUID(sec.id)).tutorId == doc_homonimo_2.personal_id


def test_integridad_asignaciones_cargos_titular_distinto_suplente_y_alertas() -> None:
    ctx = _construir_entorno()
    repo = ctx["repo"]
    servicio = ctx["servicio"]
    asig_mat = _AsignaturaFake(id=uuid.uuid4(), nombre="Matemática", nivel="secundaria")
    asig_com = _AsignaturaFake(id=uuid.uuid4(), nombre="Comunicación", nivel="secundaria")
    repo.asignaturas.extend([asig_mat, asig_com])
    doc_pendiente = PersonalActivo(uuid.uuid4(), uuid.uuid4(), "Docente Pendiente", "docente", "45556666", "pendiente")
    doc_bloqueado = PersonalActivo(uuid.uuid4(), uuid.uuid4(), "Docente Bloqueado", "docente", "47778888", "bloqueada")
    ctx["directorio"]._personal.extend([doc_pendiente, doc_bloqueado])

    sec = repo.crear_seccion(
        anio_lectivo_id=repo.anio.id,
        nivel="secundaria",
        grado=3,
        letra="B",
        tutor_id=doc_bloqueado.personal_id,
        auxiliar_id=ctx["auxiliar_1"].personal_id,
    )
    repo.guardar_asignacion(
        seccion_id=sec.id,
        asignatura_id=asig_mat.id,
        titular_id=doc_bloqueado.personal_id,
        suplente_id=None,
    )
    repo.guardar_asignacion(
        seccion_id=sec.id,
        asignatura_id=asig_com.id,
        titular_id=ctx["auxiliar_1"].personal_id,  # dato heredado incoherente
        suplente_id=None,
    )

    # Listado de secciones excluye bloqueado, incluye pendiente y marca alerta Tutor(a) bloqueado
    lista_sec = servicio.listar_secciones("Secundaria", 3)
    ids_doc_sec = {d.id for d in lista_sec.docentes_disponibles}
    assert str(doc_pendiente.personal_id) in ids_doc_sec
    assert str(doc_bloqueado.personal_id) not in ids_doc_sec
    pend_out = next(d for d in lista_sec.docentes_disponibles if d.id == str(doc_pendiente.personal_id))
    assert pend_out.estado == "pendiente"
    assert pend_out.documento_enmascarado == "****6666"
    assert lista_sec.secciones[0].alerta == "Tutor(a) bloqueado"

    # Listado de asignaciones excluye bloqueado y muestra alertas Docente bloqueado y Cargo no corresponde
    plana = servicio.listar_asignaciones(sec.id)
    assert str(doc_bloqueado.personal_id) not in {d.id for d in plana.docentes_disponibles}
    assert str(doc_pendiente.personal_id) in {d.id for d in plana.docentes_disponibles}
    mat_row = next(a for a in plana.asignaciones if a.asignatura == "Matemática")
    com_row = next(a for a in plana.asignaciones if a.asignatura == "Comunicación")
    assert mat_row.alerta == "Docente bloqueado"
    assert com_row.alerta == "Cargo no corresponde"
    assert plana.alertas_pendientes == 2

    # Auxiliar como titular o suplente -> 422 sin auditar (B3)
    with pytest.raises(DatosCatalogoInvalidosError, match="Docente"):
        servicio.actualizar_asignacion(
            ctx["admin"],
            AsignacionDocenteUpdateIn(
                seccion_id=str(sec.id),
                asignatura="Comunicación",
                titular_id=str(ctx["auxiliar_1"].personal_id),
            ),
            ip="181.65.22.14",
        )
    with pytest.raises(DatosCatalogoInvalidosError, match="Docente"):
        servicio.actualizar_asignacion(
            ctx["admin"],
            AsignacionDocenteUpdateIn(
                seccion_id=str(sec.id),
                asignatura="Comunicación",
                suplente_id=str(ctx["auxiliar_1"].personal_id),
            ),
            ip="181.65.22.14",
        )

    # Titular igual a suplente -> 422 sin auditar (B4)
    with pytest.raises(DatosCatalogoInvalidosError, match="distintos"):
        servicio.actualizar_asignacion(
            ctx["admin"],
            AsignacionDocenteUpdateIn(
                seccion_id=str(sec.id),
                asignatura="Matemática",
                titular_id=str(ctx["docente_1"].personal_id),
                suplente_id=str(ctx["docente_1"].personal_id),
            ),
            ip="181.65.22.14",
        )
    assert ctx["repo_aud"].eventos == []

    # Asignar docente pendiente es válido y luego titular=suplente contra el titular ya guardado también falla 422
    guardada = servicio.actualizar_asignacion(
        ctx["admin"],
        AsignacionDocenteUpdateIn(
            seccion_id=str(sec.id),
            asignatura="Matemática",
            titular_id=str(doc_pendiente.personal_id),
        ),
        ip="181.65.22.14",
    )
    assert guardada.titular_id == str(doc_pendiente.personal_id)
    assert guardada.alerta is None
    with pytest.raises(DatosCatalogoInvalidosError, match="distintos"):
        servicio.actualizar_asignacion(
            ctx["admin"],
            AsignacionDocenteUpdateIn(
                seccion_id=str(sec.id),
                asignatura="Matemática",
                suplente_id=str(doc_pendiente.personal_id),
            ),
            ip="181.65.22.14",
        )
    assert SeccionConHistorialError.estado_http == 409
