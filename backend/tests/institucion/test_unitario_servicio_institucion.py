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
    ConflictoVersionTrimestreError,
    DatosCatalogoInvalidosError,
    PermisoInstitucionDenegadoError,
    RecursoInstitucionNoEncontradoError,
    SeccionConEstudiantesError,
    SeccionDuplicadaError,
    TransicionTrimestreInvalidaError,
)
from app.modules.institucion.schemas import (
    AsignacionDocenteUpdateIn,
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

    def obtener_anio_vigente(self) -> _AnioFake | None:
        return self.anio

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
        self.secciones.remove(sec)
        return True

    def listar_asignaturas(self, *, nivel: str | None = None) -> list[_AsignaturaFake]:
        res = [a for a in self.asignaturas if nivel is None or a.nivel == nivel]
        return sorted(res, key=lambda a: a.nombre)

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
    docente_1 = PersonalActivo(uuid.uuid4(), uuid.uuid4(), "Prof. Julio Gamboa Rojas", "docente")
    docente_2 = PersonalActivo(uuid.uuid4(), uuid.uuid4(), "Prof. Miriam Huamaní Torres", "docente")
    docente_3 = PersonalActivo(uuid.uuid4(), uuid.uuid4(), "Prof. Lucía Tineo Prado", "docente")
    auxiliar_1 = PersonalActivo(uuid.uuid4(), uuid.uuid4(), "Sr. Héctor Palomino Ayala", "auxiliar")
    auxiliar_2 = PersonalActivo(uuid.uuid4(), uuid.uuid4(), "Sra. Elena Rojas Najarro", "auxiliar")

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
            tutor="Prof. Julio Gamboa Rojas",
            auxiliar="Sr. Héctor Palomino Ayala",
        ),
        ip="181.65.22.14",
    )
    sec_uuid = uuid.UUID(creada.id)
    assert creada.letra == "A"
    assert creada.nombre == "1.° A"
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
                tutor="Prof. Julio Gamboa Rojas",
                auxiliar="Sr. Héctor Palomino Ayala",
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
                tutor="Prof. No Existe",
                auxiliar="Sr. Héctor Palomino Ayala",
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

    # Actualizar tutor y auxiliar audita ambos cambios
    actualizada = servicio.actualizar_seccion(
        ctx["admin"],
        sec_uuid,
        SeccionUpdateIn(tutor="Prof. Lucía Tineo Prado", auxiliar="Sra. Elena Rojas Najarro"),
        ip="181.65.22.14",
    )
    assert actualizada.tutor == "Prof. Lucía Tineo Prado"
    assert actualizada.auxiliar == "Sra. Elena Rojas Najarro"
    assert ctx["repo_aud"].eventos[0]["entidad"].startswith("Auxiliar")
    assert ctx["repo_aud"].eventos[1]["entidad"].startswith("Tutor(a)")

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
            suplente="Prof. Lucía Tineo Prado",
        ),
        ip="181.65.22.14",
    )
    assert actualizada.suplente == "Prof. Lucía Tineo Prado"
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
