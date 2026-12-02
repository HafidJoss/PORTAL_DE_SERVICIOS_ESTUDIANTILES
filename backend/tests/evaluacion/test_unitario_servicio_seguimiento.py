# Spec: evaluacion · Requirement: Registro de sesiones de clase, criterios y Nota del día
# Spec: evaluacion · Requirement: Pertenencia docente por sección y persistencia de hilos de mensajes (RF04, RF24, RF25, DA05)  # noqa: E501
"""Pruebas unitarias de seguimiento diario, observaciones e hilos de ServicioEvaluacion (sin BD)."""

import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime

import pytest

from app.modules.evaluacion.exceptions import (
    PeriodoCerradoError,
    RecursoEvaluacionNoEncontradoError,
    ValidacionCnebError,
)
from app.modules.evaluacion.schemas import (
    ActividadDocenteCreateIn,
    MensajeDocenteCreateIn,
    NotasSesionPutIn,
    ObservacionDocenteCreateIn,
    RespuestaMensajeIn,
    SesionClaseCreateIn,
)
from app.modules.evaluacion.service import ServicioEvaluacion
from app.modules.identidad.service import UsuarioAutenticado
from app.modules.institucion.service import InfoAsignaturaCneb, InfoCompetenciaCneb, InfoSeccion, InfoTrimestre
from app.modules.matriculas.service import EstudianteActivoSeccion


@dataclass
class _ActividadFalsa:
    seccionId: uuid.UUID
    asignaturaId: uuid.UUID
    trimestreId: uuid.UUID
    docenteId: uuid.UUID
    competenciaId: uuid.UUID | None
    tipo: str
    titulo: str
    descripcion: str | None
    fechaActividad: date
    fechaEntrega: date | None = None
    estado: str = "borrador"
    publicadaEn: datetime | None = None
    id: uuid.UUID = field(default_factory=uuid.uuid4)


@dataclass
class _CriterioFalso:
    actividadId: uuid.UUID
    descripcion: str
    orden: int
    capacidadId: uuid.UUID | None = None
    id: uuid.UUID = field(default_factory=uuid.uuid4)


@dataclass
class _ResultadoFalso:
    actividadId: uuid.UUID
    estudianteId: uuid.UUID
    estado: str = "pendiente"
    nivel: str | None = None
    comentario: str | None = None
    calificadoEn: datetime | None = None
    version: int = 1
    id: uuid.UUID = field(default_factory=uuid.uuid4)


@dataclass
class _CalificacionCriterioFalsa:
    resultadoActividadId: uuid.UUID
    criterioSesionId: uuid.UUID
    nivel: str
    id: uuid.UUID = field(default_factory=uuid.uuid4)


@dataclass
class _NivelTrimestreFalso:
    estudianteId: uuid.UUID
    competenciaId: uuid.UUID
    trimestreId: uuid.UUID
    seccionId: uuid.UUID
    nivelSugerido: str | None = None
    nivel: str | None = None
    conclusionDescriptiva: str | None = None
    estado: str = "borrador"
    confirmadoPorId: uuid.UUID | None = None
    confirmadoEn: datetime | None = None
    version: int = 1
    id: uuid.UUID = field(default_factory=uuid.uuid4)


@dataclass
class _SituacionFinalFalsa:
    estudianteId: uuid.UUID
    anioLectivoId: uuid.UUID
    codigo: str
    observacion: str | None = None
    esManual: bool = False
    decididaPorId: uuid.UUID | None = None
    calculadaEn: datetime = field(default_factory=lambda: datetime(2026, 12, 18, 12, 0, tzinfo=UTC))
    id: uuid.UUID = field(default_factory=uuid.uuid4)


@dataclass
class _ObservacionFalsa:
    estudianteId: uuid.UUID
    seccionId: uuid.UUID
    trimestreId: uuid.UUID
    docenteId: uuid.UUID
    tipo: str
    descripcion: str
    estado: str = "publicada"
    publicadaEn: datetime | None = None
    id: uuid.UUID = field(default_factory=uuid.uuid4)


@dataclass
class _MensajeFalso:
    seccionId: uuid.UUID
    autorId: uuid.UUID
    estudianteId: uuid.UUID | None
    tipo: str
    asunto: str
    cuerpo: str
    estado: str = "publicada"
    publicadoEn: datetime | None = None
    creadoEn: datetime = field(default_factory=lambda: datetime(2026, 11, 12, 10, 0, tzinfo=UTC))
    id: uuid.UUID = field(default_factory=uuid.uuid4)


@dataclass
class _RespuestaFalsa:
    mensajeId: uuid.UUID
    autorId: uuid.UUID
    cuerpo: str
    creadoEn: datetime = field(default_factory=lambda: datetime(2026, 11, 12, 11, 0, tzinfo=UTC))
    id: uuid.UUID = field(default_factory=uuid.uuid4)


class RepoEvaluacionFalso:
    def __init__(self) -> None:
        self.actividades: dict[uuid.UUID, _ActividadFalsa] = {}
        self.criterios: dict[uuid.UUID, list[_CriterioFalso]] = {}
        self.resultados: dict[uuid.UUID, _ResultadoFalso] = {}
        self.califs_criterio: dict[tuple[uuid.UUID, uuid.UUID], _CalificacionCriterioFalsa] = {}
        self.niveles: dict[uuid.UUID, _NivelTrimestreFalso] = {}
        self.situaciones: dict[tuple[uuid.UUID, uuid.UUID], _SituacionFinalFalsa] = {}
        self.observaciones: dict[uuid.UUID, _ObservacionFalsa] = {}
        self.mensajes: dict[uuid.UUID, _MensajeFalso] = {}
        self.lecturas: set[tuple[uuid.UUID, uuid.UUID]] = set()
        self.respuestas: dict[uuid.UUID, list[_RespuestaFalsa]] = {}

    def listar_actividades_seccion(self, seccion_id: uuid.UUID, trimestre_id: uuid.UUID | None = None):
        return [
            a
            for a in self.actividades.values()
            if a.seccionId == seccion_id and (trimestre_id is None or a.trimestreId == trimestre_id)
        ]

    def obtener_actividad(self, actividad_id: uuid.UUID):
        return self.actividades.get(actividad_id)

    def crear_actividad(self, **datos) -> _ActividadFalsa:
        act = _ActividadFalsa(**datos)
        self.actividades[act.id] = act
        return act

    def publicar_actividad(self, actividad_id: uuid.UUID, ahora: datetime) -> _ActividadFalsa | None:
        act = self.actividades.get(actividad_id)
        if act is None:
            return None
        act.estado = "publicada"
        act.publicadaEn = ahora
        return act

    def crear_criterios_sesion(self, actividad_id: uuid.UUID, criterios: list[tuple[str, uuid.UUID | None]]):
        lista = [
            _CriterioFalso(actividadId=actividad_id, descripcion=desc, capacidadId=cap_id, orden=i + 1)
            for i, (desc, cap_id) in enumerate(criterios)
        ]
        self.criterios[actividad_id] = lista
        return lista

    def listar_criterios_por_actividades(self, actividad_ids: list[uuid.UUID]):
        salida = []
        for aid in actividad_ids:
            salida.extend(self.criterios.get(aid, []))
        return salida

    def listar_resultados_por_actividades(self, actividad_ids: list[uuid.UUID]):
        conjunto = set(actividad_ids)
        return [r for r in self.resultados.values() if r.actividadId in conjunto]

    def listar_resultados_estudiante(self, estudiante_id: uuid.UUID):
        return [r for r in self.resultados.values() if r.estudianteId == estudiante_id]

    def obtener_resultado(self, resultado_id: uuid.UUID):
        return self.resultados.get(resultado_id)

    def obtener_resultado_por_actividad_estudiante(self, actividad_id: uuid.UUID, estudiante_id: uuid.UUID):
        return next(
            (r for r in self.resultados.values() if r.actividadId == actividad_id and r.estudianteId == estudiante_id),
            None,
        )

    def guardar_resultado_actividad(
        self,
        *,
        actividad_id: uuid.UUID,
        estudiante_id: uuid.UUID,
        estado: str,
        nivel: str | None,
        comentario: str | None,
        calificado_en: datetime | None,
        version_esperada: int | None = None,
    ) -> _ResultadoFalso:
        existente = self.obtener_resultado_por_actividad_estudiante(actividad_id, estudiante_id)
        if existente is None:
            nuevo = _ResultadoFalso(
                actividadId=actividad_id,
                estudianteId=estudiante_id,
                estado=estado,
                nivel=nivel,
                comentario=comentario,
                calificadoEn=calificado_en,
            )
            self.resultados[nuevo.id] = nuevo
            return nuevo
        if version_esperada is not None and existente.version != version_esperada:
            from app.modules.evaluacion.exceptions import ConflictoVersionError

            raise ConflictoVersionError("El resultado de actividad fue modificado concurrentemente.")
        existente.estado = estado
        existente.nivel = nivel
        existente.comentario = comentario
        existente.calificadoEn = calificado_en
        existente.version += 1
        return existente

    def actualizar_resultado_optimista(
        self,
        resultado_id: uuid.UUID,
        version_esperada: int,
        *,
        nivel: str,
        comentario: str | None,
        calificado_en: datetime,
    ) -> _ResultadoFalso | None:
        r = self.resultados.get(resultado_id)
        if r is None or r.version != version_esperada:
            return None
        r.estado = "calificado"
        r.nivel = nivel
        r.comentario = comentario
        r.calificadoEn = calificado_en
        r.version += 1
        return r

    def guardar_calificaciones_criterio(self, resultado_id: uuid.UUID, pares: list[tuple[uuid.UUID, str]]):
        for crit_id, nivel in pares:
            self.califs_criterio[(resultado_id, crit_id)] = _CalificacionCriterioFalsa(
                resultadoActividadId=resultado_id, criterioSesionId=crit_id, nivel=nivel
            )

    def listar_calificaciones_criterio_por_resultados(self, resultado_ids: list[uuid.UUID]):
        conjunto = set(resultado_ids)
        return [c for c in self.califs_criterio.values() if c.resultadoActividadId in conjunto]

    def listar_niveles_seccion_trimestre(self, seccion_id: uuid.UUID, trimestre_id: uuid.UUID):
        return [n for n in self.niveles.values() if n.seccionId == seccion_id and n.trimestreId == trimestre_id]

    def listar_niveles_estudiante(self, estudiante_id: uuid.UUID, trimestre_ids: list[uuid.UUID]):
        conjunto = set(trimestre_ids)
        return [n for n in self.niveles.values() if n.estudianteId == estudiante_id and n.trimestreId in conjunto]

    def listar_niveles_trimestre(self, trimestre_id: uuid.UUID):
        return [n for n in self.niveles.values() if n.trimestreId == trimestre_id]

    def obtener_nivel_trimestre(self, nivel_id: uuid.UUID):
        return self.niveles.get(nivel_id)

    def obtener_nivel_por_clave(self, estudiante_id: uuid.UUID, competencia_id: uuid.UUID, trimestre_id: uuid.UUID):
        return next(
            (
                n
                for n in self.niveles.values()
                if n.estudianteId == estudiante_id
                and n.competenciaId == competencia_id
                and n.trimestreId == trimestre_id
            ),
            None,
        )

    def guardar_nivel_trimestre(
        self,
        *,
        estudiante_id: uuid.UUID,
        competencia_id: uuid.UUID,
        trimestre_id: uuid.UUID,
        seccion_id: uuid.UUID,
        nivel_sugerido: str | None,
        nivel: str | None,
        conclusion: str | None,
        estado: str,
        confirmado_por_id: uuid.UUID | None,
        confirmado_en: datetime | None,
        version_esperada: int | None = None,
    ) -> _NivelTrimestreFalso:
        existente = self.obtener_nivel_por_clave(estudiante_id, competencia_id, trimestre_id)
        if existente is None:
            nuevo = _NivelTrimestreFalso(
                estudianteId=estudiante_id,
                competenciaId=competencia_id,
                trimestreId=trimestre_id,
                seccionId=seccion_id,
                nivelSugerido=nivel_sugerido,
                nivel=nivel,
                conclusionDescriptiva=conclusion,
                estado=estado,
                confirmadoPorId=confirmado_por_id,
                confirmadoEn=confirmado_en,
            )
            self.niveles[nuevo.id] = nuevo
            return nuevo
        if version_esperada is not None and existente.version != version_esperada:
            from app.modules.evaluacion.exceptions import ConflictoVersionError

            raise ConflictoVersionError("El nivel trimestral fue modificado concurrentemente.")
        existente.nivelSugerido = nivel_sugerido
        existente.nivel = nivel
        existente.conclusionDescriptiva = conclusion
        existente.estado = estado
        existente.confirmadoPorId = confirmado_por_id
        existente.confirmadoEn = confirmado_en
        existente.version += 1
        return existente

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
    ) -> _NivelTrimestreFalso | None:
        n = self.niveles.get(nivel_id)
        if n is None or n.version != version_esperada:
            return None
        n.nivel = nivel
        n.conclusionDescriptiva = conclusion
        n.estado = estado
        n.confirmadoPorId = confirmado_por_id
        n.confirmadoEn = confirmado_en
        n.version += 1
        return n

    def obtener_situacion_final(self, estudiante_id: uuid.UUID, anio_lectivo_id: uuid.UUID):
        return self.situaciones.get((estudiante_id, anio_lectivo_id))

    def guardar_situacion_final(
        self,
        *,
        estudiante_id: uuid.UUID,
        anio_lectivo_id: uuid.UUID,
        codigo: str,
        observacion: str | None,
        es_manual: bool,
        decidida_por_id: uuid.UUID | None,
        calculada_en: datetime,
    ) -> _SituacionFinalFalsa:
        clave = (estudiante_id, anio_lectivo_id)
        existente = self.situaciones.get(clave)
        if existente is None:
            sf = _SituacionFinalFalsa(
                estudianteId=estudiante_id,
                anioLectivoId=anio_lectivo_id,
                codigo=codigo,
                observacion=observacion,
                esManual=es_manual,
                decididaPorId=decidida_por_id,
                calculadaEn=calculada_en,
            )
            self.situaciones[clave] = sf
            return sf
        existente.codigo = codigo
        existente.observacion = observacion
        existente.esManual = es_manual
        existente.decididaPorId = decidida_por_id
        existente.calculadaEn = calculada_en
        return existente

    def listar_observaciones_seccion(self, seccion_id: uuid.UUID, trimestre_id: uuid.UUID):
        return [o for o in self.observaciones.values() if o.seccionId == seccion_id and o.trimestreId == trimestre_id]

    def crear_observacion(self, **datos) -> _ObservacionFalsa:
        obs = _ObservacionFalsa(**datos)
        self.observaciones[obs.id] = obs
        return obs

    def listar_mensajes_estudiante(self, seccion_id: uuid.UUID | None, estudiante_id: uuid.UUID):
        return [
            m
            for m in self.mensajes.values()
            if m.estado == "publicada"
            and (
                m.estudianteId == estudiante_id
                or (m.estudianteId is None and seccion_id is not None and m.seccionId == seccion_id)
            )
        ]

    def listar_mensajes_autor(self, autor_id: uuid.UUID):
        return [m for m in self.mensajes.values() if m.autorId == autor_id]

    def obtener_mensaje(self, mensaje_id: uuid.UUID):
        return self.mensajes.get(mensaje_id)

    def crear_mensaje(self, **datos) -> _MensajeFalso:
        m = _MensajeFalso(**datos)
        self.mensajes[m.id] = m
        return m

    def confirmar_lectura(self, mensaje_id: uuid.UUID, usuario_id: uuid.UUID, ahora: datetime) -> bool:
        self.lecturas.add((mensaje_id, usuario_id))
        return True

    def listar_lecturas_usuario(self, usuario_id: uuid.UUID, mensaje_ids: list[uuid.UUID]) -> set[uuid.UUID]:
        return {mid for (mid, uid) in self.lecturas if uid == usuario_id and mid in set(mensaje_ids)}

    def listar_respuestas_mensajes(self, mensaje_ids: list[uuid.UUID]):
        salida = []
        for mid in mensaje_ids:
            salida.extend(self.respuestas.get(mid, []))
        return salida

    def crear_respuesta_mensaje(self, *, mensaje_id: uuid.UUID, autor_id: uuid.UUID, cuerpo: str, creado_en: datetime):
        r = _RespuestaFalsa(mensajeId=mensaje_id, autorId=autor_id, cuerpo=cuerpo, creadoEn=creado_en)
        self.respuestas.setdefault(mensaje_id, []).append(r)
        return r


class InstitucionEvaluacionFalsa:
    def __init__(self, *, estado_t3: str = "enEvaluacion") -> None:
        self.anio_id = uuid.uuid4()
        self.sec_id = uuid.uuid4()
        self.asig_id = uuid.uuid4()
        self.comp1_id = uuid.uuid4()
        self.comp2_id = uuid.uuid4()
        self.comp_trans_id = uuid.uuid4()
        self.cap1_id = uuid.uuid4()
        self.cap2_id = uuid.uuid4()
        self.t1 = InfoTrimestre(uuid.uuid4(), self.anio_id, 1, "I Trimestre", "cerrado", True, 1)
        self.t2 = InfoTrimestre(uuid.uuid4(), self.anio_id, 2, "II Trimestre", "cerrado", True, 1)
        self.t3 = InfoTrimestre(uuid.uuid4(), self.anio_id, 3, "III Trimestre", estado_t3, False, 1)
        self.seccion = InfoSeccion(
            self.sec_id, self.anio_id, "Secundaria", 3, "B", "3.° B", uuid.uuid4(), "Julio Gamboa Rojas"
        )
        self.asig = InfoAsignaturaCneb(
            id=self.asig_id,
            nombre="Matemática",
            nivel="Secundaria",
            competencias=(
                InfoCompetenciaCneb(
                    id=self.comp1_id,
                    asignatura_id=self.asig_id,
                    codigo="C1",
                    nombre="Resuelve problemas de cantidad",
                    es_transversal=False,
                    capacidades=((self.cap1_id, "Traduce cantidades"), (self.cap2_id, "Comunica comprensión")),
                ),
                InfoCompetenciaCneb(
                    id=self.comp2_id,
                    asignatura_id=self.asig_id,
                    codigo="C2",
                    nombre="Resuelve problemas de regularidad",
                    es_transversal=False,
                    capacidades=((uuid.uuid4(), "Modela relaciones"),),
                ),
            ),
        )
        self.transversales = [
            InfoCompetenciaCneb(
                id=self.comp_trans_id,
                asignatura_id=None,
                codigo="CT1",
                nombre="Entornos virtuales TIC",
                es_transversal=True,
                capacidades=(),
            )
        ]

    def obtener_anio_vigente(self):
        return type("Anio", (), {"id": self.anio_id, "anio": 2026})()

    def obtener_info_seccion(self, seccion_id: uuid.UUID) -> InfoSeccion:
        return self.seccion

    def listar_secciones_vigentes_info(self) -> list[InfoSeccion]:
        return [self.seccion]

    def listar_secciones_de_docente_info(self, personal_id: uuid.UUID) -> list[InfoSeccion]:
        return [self.seccion]

    def listar_trimestres_vigentes_info(self) -> list[InfoTrimestre]:
        return [self.t1, self.t2, self.t3]

    def obtener_trimestre_actual_info(self) -> InfoTrimestre:
        return self.t3

    def obtener_trimestre_por_numero_o_id(self, identificador):
        for t in (self.t1, self.t2, self.t3):
            if str(t.numero) == str(identificador) or str(t.id) == str(identificador):
                return t
        raise KeyError(identificador)

    def listar_catalogo_cneb_nivel(self, nivel_etiqueta: str) -> list[InfoAsignaturaCneb]:
        return [self.asig]

    def listar_competencias_transversales_info(self) -> list[InfoCompetenciaCneb]:
        return list(self.transversales)

    def obtener_asignatura_docente_en_seccion(
        self, personal_id: uuid.UUID, seccion_id: uuid.UUID
    ) -> InfoAsignaturaCneb:
        return self.asig

    def docente_asignado_a_seccion(self, personal_id: uuid.UUID, seccion_id: uuid.UUID) -> bool:
        return seccion_id == self.sec_id

    def marcar_trimestre_cerrado(self, actor, trimestre_id, version_esperada, *, ip):
        self.t3 = InfoTrimestre(
            self.t3.id, self.t3.anio_lectivo_id, self.t3.numero, self.t3.nombre, "cerrado", False, self.t3.version + 1
        )
        return self.t3


class MatriculasEvaluacionFalsa:
    def __init__(self, sec_id: uuid.UUID, estudiantes: list[EstudianteActivoSeccion]) -> None:
        self._sec_id = sec_id
        self._estudiantes = estudiantes

    def listar_estudiantes_activos_seccion(self, seccion_id: uuid.UUID) -> list[EstudianteActivoSeccion]:
        return list(self._estudiantes) if seccion_id == self._sec_id else []


class AuditoriaEvaluacionFalsa:
    def __init__(self) -> None:
        self.eventos: list[dict] = []

    def registrar(self, **kwargs) -> None:
        self.eventos.append(kwargs)


def _actor(rol: str = "docente") -> UsuarioAutenticado:
    return UsuarioAutenticado(
        id=uuid.uuid4(),
        rol=rol,
        documento="41257836",
        version_sesion=0,
        inicio_sesion=datetime(2026, 11, 12, 8, 0, tzinfo=UTC),
        csrf="csrf",
    )


def _escenario(*, estado_t3: str = "enEvaluacion"):
    repo = RepoEvaluacionFalso()
    inst = InstitucionEvaluacionFalsa(estado_t3=estado_t3)
    est1 = EstudianteActivoSeccion(uuid.uuid4(), "Luis Ángel Quispe Huamán", "72458193", "05123487210042")
    est2 = EstudianteActivoSeccion(uuid.uuid4(), "Sofía Quispe Huamán", "78120046", "05123487210187")
    mat = MatriculasEvaluacionFalsa(inst.sec_id, [est1, est2])
    aud = AuditoriaEvaluacionFalsa()
    servicio = ServicioEvaluacion(
        repo,
        institucion=inst,
        matriculas=mat,
        auditoria=aud,
        nombre_actor=lambda u: "Prof. Julio Gamboa Rojas",
        reloj=lambda: datetime(2026, 11, 12, 12, 0, tzinfo=UTC),
    )
    return servicio, repo, inst, aud, est1, est2


def test_crear_y_calificar_sesion_k1_k4_calcula_mediana_y_bloquea_criterios_incompletos():
    servicio, repo, inst, _, est1, est2 = _escenario()
    docente = _actor("docente")
    personal_id = uuid.uuid4()

    sesion = servicio.crear_sesion_clase(
        personal_id=personal_id,
        seccion_id=inst.sec_id,
        datos=SesionClaseCreateIn(
            competencia="C1",
            capacidad_idx=0,
            tema="Ecuaciones lineales en contexto",
            evidencia="Ficha",
            fecha="2026-11-12",
            criterios=["K1", "K2", "K3", "K4"],
        ),
    )
    assert sesion.estado == "pendiente"
    assert len(sesion.criterios) == 4

    with pytest.raises(ValidacionCnebError):
        servicio.guardar_notas_sesion(
            docente,
            personal_id=personal_id,
            seccion_id=inst.sec_id,
            sesion_id=uuid.UUID(sesion.id),
            datos=NotasSesionPutIn(notas_por_estudiante={"0": ["A", "A", "AD", "A"]}, publicar=True),
            ip="181.65.22.14",
        )

    publicada = servicio.guardar_notas_sesion(
        docente,
        personal_id=personal_id,
        seccion_id=inst.sec_id,
        sesion_id=uuid.UUID(sesion.id),
        datos=NotasSesionPutIn(
            notas_por_estudiante={"0": ["C", "B", "A", "AD"], "1": ["A", "A", "AD", "AD"]},
            publicar=True,
        ),
        ip="181.65.22.14",
    )
    assert publicada.estado == "registrada"
    res_est1 = repo.obtener_resultado_por_actividad_estudiante(uuid.UUID(sesion.id), est1.estudiante_id)
    res_est2 = repo.obtener_resultado_por_actividad_estudiante(uuid.UUID(sesion.id), est2.estudiante_id)
    assert res_est1 is not None and res_est1.nivel == "b"  # mediana de [C, B, A, AD] -> B
    assert res_est2 is not None and res_est2.nivel == "a"  # mediana de [A, A, AD, AD] -> A


def test_actividades_observaciones_y_mensajes_con_lectura_idempotente_y_respuestas():
    servicio, repo, inst, _, est1, _ = _escenario()
    docente = _actor("docente")
    estudiante = _actor("estudiante")
    personal_id = uuid.uuid4()

    act = servicio.crear_actividad(
        personal_id=personal_id,
        seccion_id=inst.sec_id,
        datos=ActividadDocenteCreateIn(
            titulo="Taller de funciones lineales",
            fecha_entrega="2026-11-24",
            competencia="C2",
            descripcion="Resolver ejercicios 1 al 8.",
            estado="borrador",
        ),
    )
    assert act.estado == "borrador"
    pub = servicio.publicar_actividad(personal_id=personal_id, actividad_id=uuid.UUID(act.id))
    assert pub.estado == "publicada"

    obs = servicio.registrar_observacion(
        personal_id=personal_id,
        seccion_id=inst.sec_id,
        datos=ObservacionDocenteCreateIn(estudiante_idx=0, tipo="Positiva", texto="Excelente participación."),
    )
    assert obs.tipo == "Positiva"

    msg = servicio.enviar_mensaje_docente(
        docente,
        personal_id=personal_id,
        datos=MensajeDocenteCreateIn(
            tipo="Tarea",
            seccion_id=str(inst.sec_id),
            estudiante_idx=0,
            asunto="Recordatorio de práctica",
            cuerpo="Repasar los ejercicios de la ficha para el lunes.",
        ),
    )
    bandeja_antes = servicio.listar_mensajes_estudiante(
        estudiante, estudiante_id=est1.estudiante_id, seccion_id=inst.sec_id
    )
    assert bandeja_antes.sin_leer == 1

    lectura = servicio.confirmar_lectura_mensaje(estudiante, mensaje_id=uuid.UUID(msg.id))
    assert lectura.lectura_confirmada is True
    # Lectura idempotente
    servicio.confirmar_lectura_mensaje(estudiante, mensaje_id=uuid.UUID(msg.id))

    bandeja_despues = servicio.listar_mensajes_estudiante(
        estudiante, estudiante_id=est1.estudiante_id, seccion_id=inst.sec_id
    )
    assert bandeja_despues.sin_leer == 0

    resp = servicio.responder_mensaje(
        estudiante,
        mensaje_id=uuid.UUID(msg.id),
        datos=RespuestaMensajeIn(contenido="Entendido profesor, ya estoy repasando."),
    )
    assert resp.mensaje_id == msg.id
    assert len(repo.respuestas[uuid.UUID(msg.id)]) == 1


def test_seguimiento_diario_bloqueado_en_cierre_preliminar_o_cerrado():
    servicio, _, inst, _, _, _ = _escenario(estado_t3="cierrePreliminar")
    with pytest.raises(PeriodoCerradoError):
        servicio.crear_actividad(
            personal_id=uuid.uuid4(),
            seccion_id=inst.sec_id,
            datos=ActividadDocenteCreateIn(
                titulo="Actividad fuera de etapa",
                fecha_entrega="2026-11-24",
                competencia="C1",
            ),
        )

    with pytest.raises(RecursoEvaluacionNoEncontradoError):
        servicio.publicar_actividad(personal_id=uuid.uuid4(), actividad_id=uuid.uuid4())
