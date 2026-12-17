# Spec: asistencia · Requirement: Registro diario de asistencia por sección para el Auxiliar (RF19, HU11, AC04, AC07)
# Spec: asistencia · Requirement: Revisión y resolución de justificaciones escritas por el Auxiliar (RF19, RF20, RF18, AC04)  # noqa: E501
# Spec: asistencia · Requirement: Consulta multi-hijo de asistencia mensual y envío de justificaciones escritas del apoderado (RF20, HU16, DA05, RC08)  # noqa: E501
"""Pruebas unitarias de ServicioAsistencia con repositorios y colaboradores falsos (sin BD)."""

import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime

import pytest

from app.core.ocupacion import ContextoEstudiante
from app.modules.asistencia.exceptions import (
    CodigoAsistenciaInvalidoError,
    EstudianteFueraDeNominaError,
    IncidenciaNoEncontradaError,
    IncidenciaNoJustificableError,
    JustificacionNoEncontradaError,
    JustificacionYaResueltaError,
    RespuestaJustificacionInvalidaError,
)
from app.modules.asistencia.schemas import (
    JustificacionCreateIn,
    RegistroDiarioItemIn,
    RegistroDiarioMasivoIn,
    ResolverJustificacionIn,
)
from app.modules.asistencia.service import ServicioAsistencia
from app.modules.identidad.service import UsuarioAutenticado


@dataclass
class _RegistroFalso:
    estudianteId: uuid.UUID
    seccionId: uuid.UUID
    fecha: date
    codigo: str
    registradoPorId: uuid.UUID
    observacion: str | None = None
    id: uuid.UUID = field(default_factory=uuid.uuid4)


@dataclass
class _JustificacionFalsa:
    registroAsistenciaId: uuid.UUID
    estudianteId: uuid.UUID
    solicitanteId: uuid.UUID
    motivo: str
    estado: str = "enRevision"
    respuesta: str | None = None
    resueltaPorId: uuid.UUID | None = None
    resueltaEn: datetime | None = None
    id: uuid.UUID = field(default_factory=uuid.uuid4)


@dataclass(frozen=True)
class _EstudianteActivoFalso:
    estudiante_id: uuid.UUID
    nombre_completo: str
    documento: str
    codigo_siagie: str


@dataclass(frozen=True)
class _InfoSeccionFalsa:
    id: uuid.UUID
    nombre: str


class _RepoAsistenciaFalso:
    def __init__(self) -> None:
        self.registros: dict[uuid.UUID, _RegistroFalso] = {}
        self.justificaciones: dict[uuid.UUID, _JustificacionFalsa] = {}

    def listar_mes_estudiante(self, estudiante_id: uuid.UUID, anio: int, mes: int) -> list[_RegistroFalso]:
        return sorted(
            [
                r
                for r in self.registros.values()
                if r.estudianteId == estudiante_id and r.fecha.year == anio and r.fecha.month == mes
            ],
            key=lambda r: r.fecha,
        )

    def listar_justificaciones_por_registros(self, registro_ids: list[uuid.UUID]) -> list[_JustificacionFalsa]:
        conjunto = set(registro_ids)
        return [j for j in self.justificaciones.values() if j.registroAsistenciaId in conjunto]

    def obtener_registro(self, registro_id: uuid.UUID) -> _RegistroFalso | None:
        return self.registros.get(registro_id)

    def obtener_justificacion_por_registro(self, registro_id: uuid.UUID) -> _JustificacionFalsa | None:
        return next((j for j in self.justificaciones.values() if j.registroAsistenciaId == registro_id), None)

    def crear_justificacion(
        self,
        *,
        registro_id: uuid.UUID,
        estudiante_id: uuid.UUID,
        solicitante_id: uuid.UUID,
        motivo: str,
    ) -> _JustificacionFalsa:
        j = _JustificacionFalsa(
            registroAsistenciaId=registro_id,
            estudianteId=estudiante_id,
            solicitanteId=solicitante_id,
            motivo=motivo,
        )
        self.justificaciones[j.id] = j
        return j

    def listar_seccion_fecha(self, seccion_id: uuid.UUID, fecha: date) -> list[_RegistroFalso]:
        return [r for r in self.registros.values() if r.seccionId == seccion_id and r.fecha == fecha]

    def guardar_registro_diario(
        self,
        *,
        estudiante_id: uuid.UUID,
        seccion_id: uuid.UUID,
        fecha: date,
        codigo: str,
        registrado_por_id: uuid.UUID,
        observacion: str | None,
    ) -> _RegistroFalso:
        existente = next(
            (r for r in self.registros.values() if r.estudianteId == estudiante_id and r.fecha == fecha),
            None,
        )
        if existente is not None:
            existente.seccionId = seccion_id
            existente.codigo = codigo
            existente.registradoPorId = registrado_por_id
            existente.observacion = observacion
            return existente
        nuevo = _RegistroFalso(
            estudianteId=estudiante_id,
            seccionId=seccion_id,
            fecha=fecha,
            codigo=codigo,
            registradoPorId=registrado_por_id,
            observacion=observacion,
        )
        self.registros[nuevo.id] = nuevo
        return nuevo

    def listar_justificaciones_seccion(self, seccion_id: uuid.UUID) -> list[tuple[_JustificacionFalsa, _RegistroFalso]]:
        salida = []
        for j in self.justificaciones.values():
            r = self.registros.get(j.registroAsistenciaId)
            if r is not None and r.seccionId == seccion_id:
                salida.append((j, r))
        return salida

    def obtener_justificacion_con_registro(
        self, justificacion_id: uuid.UUID
    ) -> tuple[_JustificacionFalsa, _RegistroFalso] | None:
        j = self.justificaciones.get(justificacion_id)
        if j is None:
            return None
        r = self.registros.get(j.registroAsistenciaId)
        if r is None:
            return None
        return j, r

    def actualizar_resolucion_justificacion(
        self,
        *,
        justificacion_id: uuid.UUID,
        nuevo_estado: str,
        nuevo_codigo_registro: str,
        respuesta: str,
        resuelta_por_id: uuid.UUID,
        resuelta_en: datetime,
    ) -> tuple[_JustificacionFalsa, _RegistroFalso]:
        j = self.justificaciones[justificacion_id]
        r = self.registros[j.registroAsistenciaId]
        j.estado = nuevo_estado
        j.respuesta = respuesta
        j.resueltaPorId = resuelta_por_id
        j.resueltaEn = resuelta_en
        r.codigo = nuevo_codigo_registro
        return j, r


class _InstitucionFalsa:
    def __init__(self, secciones: dict[uuid.UUID, _InfoSeccionFalsa]) -> None:
        self._secciones = secciones
        self.llamadas_lote: list[list[uuid.UUID]] = []

    def obtener_info_seccion(self, seccion_id: uuid.UUID) -> _InfoSeccionFalsa:
        return self._secciones[seccion_id]

    def obtener_info_secciones_por_ids(self, seccion_ids: list[uuid.UUID]) -> dict[uuid.UUID, _InfoSeccionFalsa]:
        self.llamadas_lote.append(list(seccion_ids))
        return {sid: self._secciones[sid] for sid in seccion_ids if sid in self._secciones}


class _MatriculasFalsa:
    def __init__(self, nominas: dict[uuid.UUID, list[_EstudianteActivoFalso]]) -> None:
        self._nominas = nominas

    def listar_estudiantes_activos_seccion(self, seccion_id: uuid.UUID) -> list[_EstudianteActivoFalso]:
        return list(self._nominas.get(seccion_id, []))


class _AuditoriaFalsa:
    def __init__(self) -> None:
        self.eventos: list[dict] = []

    def registrar(self, **kwargs) -> None:
        self.eventos.append(kwargs)


class _ContextoEscolarFalso:
    def __init__(self, mapa: dict[uuid.UUID, ContextoEstudiante]) -> None:
        self._mapa = mapa

    def contexto_estudiantes(self, sesion, estudiante_ids):
        return {eid: self._mapa[eid] for eid in estudiante_ids if eid in self._mapa}

    def secciones_de_docente(self, sesion, personal_id):
        return []


def _actor(rol: str = "auxiliar") -> UsuarioAutenticado:
    return UsuarioAutenticado(
        id=uuid.uuid4(),
        rol=rol,
        documento="20045671",
        version_sesion=0,
        inicio_sesion=datetime(2026, 11, 10, 8, 0, tzinfo=UTC),
        csrf="csrf",
    )


def _armar_escenario():
    sec_id = uuid.uuid4()
    est1 = _EstudianteActivoFalso(uuid.uuid4(), "Luis Ángel Quispe Huamán", "72458193", "05123487210042")
    est2 = _EstudianteActivoFalso(uuid.uuid4(), "Sofía Quispe Huamán", "78120046", "05123487210187")
    repo = _RepoAsistenciaFalso()
    auditoria = _AuditoriaFalsa()
    servicio = ServicioAsistencia(
        repo,
        institucion=_InstitucionFalsa({sec_id: _InfoSeccionFalsa(sec_id, "3.° B")}),
        matriculas=_MatriculasFalsa({sec_id: [est1, est2]}),
        auditoria=auditoria,
        contexto_escolar=_ContextoEscolarFalso(
            {est1.estudiante_id: ContextoEstudiante("3.° B", "Julio Gamboa Rojas")}
        ),
        nombre_actor=lambda u: "Héctor Palomino Ayala",
        reloj=lambda: datetime(2026, 11, 10, 12, 0, tzinfo=UTC),
    )
    return servicio, repo, auditoria, sec_id, est1, est2


def test_consulta_mensual_calcula_kpis_dias_e_incidencias():
    servicio, repo, _, sec_id, est1, _ = _armar_escenario()
    aux_personal_id = uuid.uuid4()
    r1 = repo.guardar_registro_diario(
        estudiante_id=est1.estudiante_id,
        seccion_id=sec_id,
        fecha=date(2026, 11, 2),
        codigo="p",
        registrado_por_id=aux_personal_id,
        observacion=None,
    )
    r2 = repo.guardar_registro_diario(
        estudiante_id=est1.estudiante_id,
        seccion_id=sec_id,
        fecha=date(2026, 11, 4),
        codigo="t",
        registrado_por_id=aux_personal_id,
        observacion="Ingreso 08:09.",
    )
    r3 = repo.guardar_registro_diario(
        estudiante_id=est1.estudiante_id,
        seccion_id=sec_id,
        fecha=date(2026, 11, 6),
        codigo="fj",
        registrado_por_id=aux_personal_id,
        observacion="Cita médica.",
    )

    salida = servicio.obtener_asistencia_mensual(est1.estudiante_id, mes=11, anio=2026)

    assert salida.seccion == "3.° B"
    assert salida.kpis.presentes == 1
    assert salida.kpis.tardanzas == 1
    assert salida.kpis.justificadas == 1
    assert salida.kpis.porcentaje == "100%"
    assert [d.codigo for d in salida.dias] == ["P", "T", "FJ"]
    assert [i.id for i in salida.incidencias] == [str(r2.id), str(r3.id)]
    assert salida.incidencias[0].puede_justificar is True
    assert salida.incidencias[1].puede_justificar is False
    assert r1.id is not None


def test_enviar_justificacion_escrita_persiste_y_bloquea_duplicados_o_inexistentes():
    servicio, repo, _, sec_id, est1, _ = _armar_escenario()
    reg_t = repo.guardar_registro_diario(
        estudiante_id=est1.estudiante_id,
        seccion_id=sec_id,
        fecha=date(2026, 11, 4),
        codigo="t",
        registrado_por_id=uuid.uuid4(),
        observacion="Ingreso tarde.",
    )
    apoderado = _actor("apoderado")

    creada = servicio.enviar_justificacion(
        apoderado,
        estudiante_id=est1.estudiante_id,
        datos=JustificacionCreateIn(
            incidencia_id=str(reg_t.id),
            motivo="Salud / Cita médica",
            detalle="Tuvo control médico temprano y presentó constancia.",
        ),
    )
    assert creada.estado == "en_revision"
    assert creada.incidencia_id == str(reg_t.id)

    with pytest.raises(IncidenciaNoJustificableError):
        servicio.enviar_justificacion(
            apoderado,
            estudiante_id=est1.estudiante_id,
            datos=JustificacionCreateIn(
                incidencia_id=str(reg_t.id),
                motivo="Salud",
                detalle="Intento duplicado de justificación.",
            ),
        )

    with pytest.raises(IncidenciaNoEncontradaError):
        servicio.enviar_justificacion(
            apoderado,
            estudiante_id=est1.estudiante_id,
            datos=JustificacionCreateIn(
                incidencia_id=str(uuid.uuid4()),
                motivo="Salud",
                detalle="No existe el registro indicado.",
            ),
        )


def test_toma_diaria_idempotente_y_validacion_de_nomina_y_codigo():
    servicio, repo, _, sec_id, est1, est2 = _armar_escenario()
    personal_id = uuid.uuid4()
    fecha = date(2026, 11, 10)

    primera = servicio.registrar_asistencia_diaria(
        seccion_id=sec_id,
        personal_id=personal_id,
        datos=RegistroDiarioMasivoIn(
            fecha=fecha,
            registros=[
                RegistroDiarioItemIn(estudiante_id=str(est1.estudiante_id), codigo="P"),
                RegistroDiarioItemIn(estudiante_id=str(est2.estudiante_id), codigo="F", observacion="Ausente"),
            ],
        ),
    )
    assert primera.registrados == 2
    assert len(repo.registros) == 2

    # Reenvío idempotente sobre la misma fecha corrige sin duplicar
    segunda = servicio.registrar_asistencia_diaria(
        seccion_id=sec_id,
        personal_id=personal_id,
        datos=RegistroDiarioMasivoIn(
            fecha=fecha,
            registros=[
                RegistroDiarioItemIn(estudiante_id=str(est2.estudiante_id), codigo="T", observacion="Llegó 08:05"),
            ],
        ),
    )
    assert len(repo.registros) == 2
    fila_est2 = next(f for f in segunda.filas if f.estudiante_id == str(est2.estudiante_id))
    assert fila_est2.codigo == "T"

    with pytest.raises(EstudianteFueraDeNominaError):
        servicio.registrar_asistencia_diaria(
            seccion_id=sec_id,
            personal_id=personal_id,
            datos=RegistroDiarioMasivoIn(
                fecha=fecha,
                registros=[RegistroDiarioItemIn(estudiante_id=str(uuid.uuid4()), codigo="P")],
            ),
        )

    with pytest.raises(CodigoAsistenciaInvalidoError):
        servicio.registrar_asistencia_diaria(
            seccion_id=sec_id,
            personal_id=personal_id,
            datos=RegistroDiarioMasivoIn(
                fecha=fecha,
                registros=[RegistroDiarioItemIn(estudiante_id=str(est1.estudiante_id), codigo="ZZ")],
            ),
        )


def test_resolver_justificacion_aprueba_rechaza_audita_y_bloquea_doble_resolucion():
    servicio, repo, auditoria, sec_id, est1, est2 = _armar_escenario()
    aux = _actor("auxiliar")
    reg_f = repo.guardar_registro_diario(
        estudiante_id=est1.estudiante_id,
        seccion_id=sec_id,
        fecha=date(2026, 11, 5),
        codigo="f",
        registrado_por_id=uuid.uuid4(),
        observacion=None,
    )
    just_f = repo.crear_justificacion(
        registro_id=reg_f.id,
        estudiante_id=est1.estudiante_id,
        solicitante_id=uuid.uuid4(),
        motivo="Cita médica",
    )

    aprobada = servicio.resolver_justificacion(
        aux,
        seccion_id=sec_id,
        justificacion_id=just_f.id,
        datos=ResolverJustificacionIn(accion="aprobar", respuesta="Constancia verificada."),
        ip="181.65.22.14",
    )
    assert aprobada.estado == "aprobada"
    assert aprobada.codigo_asistencia == "FJ"
    assert repo.registros[reg_f.id].codigo == "fj"
    assert len(auditoria.eventos) == 1
    assert auditoria.eventos[0]["antes"] == "F (en_revision)"
    assert auditoria.eventos[0]["despues"] == "FJ (aprobada)"
    assert auditoria.eventos[0]["ip"] == "181.65.22.14"

    with pytest.raises(JustificacionYaResueltaError):
        servicio.resolver_justificacion(
            aux,
            seccion_id=sec_id,
            justificacion_id=just_f.id,
            datos=ResolverJustificacionIn(accion="rechazar", respuesta="No procede."),
            ip="181.65.22.14",
        )

    reg_t = repo.guardar_registro_diario(
        estudiante_id=est2.estudiante_id,
        seccion_id=sec_id,
        fecha=date(2026, 11, 6),
        codigo="t",
        registrado_por_id=uuid.uuid4(),
        observacion=None,
    )
    just_t = repo.crear_justificacion(
        registro_id=reg_t.id,
        estudiante_id=est2.estudiante_id,
        solicitante_id=uuid.uuid4(),
        motivo="Tráfico",
    )

    with pytest.raises(RespuestaJustificacionInvalidaError):
        servicio.resolver_justificacion(
            aux,
            seccion_id=sec_id,
            justificacion_id=just_t.id,
            datos=ResolverJustificacionIn(accion="rechazar", respuesta=""),
            ip="181.65.22.14",
        )

    rechazada = servicio.resolver_justificacion(
        aux,
        seccion_id=sec_id,
        justificacion_id=just_t.id,
        datos=ResolverJustificacionIn(accion="rechazar", respuesta="No se adjuntó sustento en cuaderno de control."),
        ip="181.65.22.14",
    )
    assert rechazada.estado == "rechazada"
    assert rechazada.codigo_asistencia == "T"
    assert len(auditoria.eventos) == 2

    with pytest.raises(JustificacionNoEncontradaError):
        servicio.resolver_justificacion(
            aux,
            seccion_id=sec_id,
            justificacion_id=uuid.uuid4(),
            datos=ResolverJustificacionIn(accion="aprobar"),
            ip="181.65.22.14",
        )


def test_asistencia_mensual_rotula_seccion_de_origen_tras_traslado_y_sin_traslado() -> None:
    sec_3c = uuid.uuid4()
    sec_3b = uuid.uuid4()
    mateo = _EstudianteActivoFalso(uuid.uuid4(), "Mateo Ccori Paredes", "72458900", "05123487210888")
    sofia = _EstudianteActivoFalso(uuid.uuid4(), "Sofía Quispe Huamán", "78120046", "05123487210187")
    repo = _RepoAsistenciaFalso()
    inst = _InstitucionFalsa(
        {
            sec_3c: _InfoSeccionFalsa(sec_3c, "3.° C"),
            sec_3b: _InfoSeccionFalsa(sec_3b, "3.° B"),
        }
    )
    servicio = ServicioAsistencia(
        repo,
        institucion=inst,
        matriculas=_MatriculasFalsa({sec_3b: [mateo, sofia]}),
        auditoria=_AuditoriaFalsa(),
        contexto_escolar=_ContextoEscolarFalso(
            {
                mateo.estudiante_id: ContextoEstudiante("3.° B", "Julio Gamboa", seccion_id=sec_3b),
                sofia.estudiante_id: ContextoEstudiante("3.° B", "Julio Gamboa", seccion_id=sec_3b),
            }
        ),
        nombre_actor=lambda _u: "Héctor Palomino",
        reloj=lambda: datetime(2026, 12, 20, 12, 0, tzinfo=UTC),
    )

    # Mateo tuvo asistencia P en 3.° C el 16 dic y luego P en 3.° B el 18 dic
    repo.guardar_registro_diario(
        estudiante_id=mateo.estudiante_id,
        seccion_id=sec_3c,
        fecha=date(2026, 12, 16),
        codigo="p",
        registrado_por_id=uuid.uuid4(),
        observacion=None,
    )
    repo.guardar_registro_diario(
        estudiante_id=mateo.estudiante_id,
        seccion_id=sec_3b,
        fecha=date(2026, 12, 18),
        codigo="p",
        registrado_por_id=uuid.uuid4(),
        observacion=None,
    )
    # Sofía permaneció todo el mes en 3.° B
    repo.guardar_registro_diario(
        estudiante_id=sofia.estudiante_id,
        seccion_id=sec_3b,
        fecha=date(2026, 12, 16),
        codigo="p",
        registrado_por_id=uuid.uuid4(),
        observacion=None,
    )

    mes_mateo = servicio.obtener_asistencia_mensual(mateo.estudiante_id, mes=12, anio=2026)
    assert mes_mateo.seccion == "3.° B"
    assert mes_mateo.kpis.presentes == 2
    assert [(d.dia, d.codigo, d.seccion) for d in mes_mateo.dias] == [
        (16, "P", "3.° C"),
        (18, "P", "3.° B"),
    ]
    assert len(inst.llamadas_lote) == 1

    mes_sofia = servicio.obtener_asistencia_mensual(sofia.estudiante_id, mes=12, anio=2026)
    assert mes_sofia.seccion == "3.° B"
    assert [(d.dia, d.codigo, d.seccion) for d in mes_sofia.dias] == [(16, "P", "3.° B")]
