# Spec: seguimiento · Requirement: Composición real de seguimiento multi-hijo, cursor en novedades y última visita (RF01, RF26, DA05, ADR-006)  # noqa: E501
# Spec: seguimiento · Requirement: Avance de calificaciones, asistencia y pendientes por sección (RF31, HU17, AC04)
"""Pruebas unitarias de ServicioSeguimiento con repositorio y servicios dobles (sin BD)."""

import uuid
from datetime import UTC, datetime

import pytest

from app.core.ocupacion import ContextoEstudiante
from app.modules.asistencia.schemas import AsistenciaMesOut, KpisAsistenciaOut
from app.modules.evaluacion.schemas import (
    ActividadOut,
    CalificacionesEstudianteOut,
    CompetenciaNivelOut,
    CursoCalificacionesOut,
    ListaActividadesOut,
    ListaMensajesOut,
    MensajeOut,
)
from app.modules.identidad.service import UsuarioAutenticado
from app.modules.institucion.service import InfoAsignaturaCneb, InfoCompetenciaCneb, InfoSeccion, InfoTrimestre
from app.modules.matriculas.service import EstudianteActivoSeccion
from app.modules.seguimiento.exceptions import SeccionSinAlcanceError
from app.modules.seguimiento.service import ServicioSeguimiento


class RepoSeguimientoFalso:
    def __init__(self) -> None:
        self.visitas: dict[tuple[uuid.UUID, uuid.UUID], datetime] = {}

    def obtener_ultima_visita(self, usuario_id: uuid.UUID, estudiante_id: uuid.UUID) -> datetime | None:
        return self.visitas.get((usuario_id, estudiante_id))

    def registrar_ultima_visita(self, usuario_id: uuid.UUID, estudiante_id: uuid.UUID, ahora: datetime) -> datetime:
        self.visitas[(usuario_id, estudiante_id)] = ahora
        return ahora


class _InstitucionSeguimientoFalsa:
    def __init__(self, tutor_id: uuid.UUID) -> None:
        self.anio_id = uuid.uuid4()
        self.sec1_id = uuid.uuid4()
        self.sec2_id = uuid.uuid4()
        self.asig_id = uuid.uuid4()
        self.t3 = InfoTrimestre(uuid.uuid4(), self.anio_id, 3, "III Trimestre", "enEvaluacion", False, 1)
        self.sec1 = InfoSeccion(self.sec1_id, self.anio_id, "Secundaria", 3, "B", "3.° B", tutor_id, "Julio Gamboa")
        self.sec2 = InfoSeccion(self.sec2_id, self.anio_id, "Secundaria", 1, "A", "1.° A", uuid.uuid4(), "Otro Tutor")
        self.asig = InfoAsignaturaCneb(
            id=self.asig_id,
            nombre="Matemática",
            nivel="Secundaria",
            competencias=(
                InfoCompetenciaCneb(uuid.uuid4(), self.asig_id, "M1", "Resuelve problemas de cantidad", False, ()),
                InfoCompetenciaCneb(uuid.uuid4(), self.asig_id, "M2", "Resuelve problemas de regularidad", False, ()),
            ),
        )

    def obtener_anio_vigente(self):
        return type("Anio", (), {"id": self.anio_id, "anio": 2026})()

    def obtener_trimestre_actual_info(self):
        return self.t3

    def listar_secciones_vigentes_info(self):
        return [self.sec1, self.sec2]

    def listar_secciones_de_docente_info(self, personal_id: uuid.UUID):
        return [self.sec1]

    def obtener_info_seccion(self, seccion_id: uuid.UUID):
        return self.sec1 if seccion_id == self.sec1_id else self.sec2

    def listar_catalogo_cneb_nivel(self, nivel_etiqueta: str):
        return [self.asig]

    def obtener_asignatura_docente_en_seccion(self, personal_id: uuid.UUID, seccion_id: uuid.UUID):
        return self.asig


class _EvaluacionSeguimientoFalsa:
    def __init__(self, est1_id: uuid.UUID, est2_id: uuid.UUID) -> None:
        self._est1 = est1_id
        self._est2 = est2_id
        self._asig_id = str(uuid.uuid4())

    def obtener_calificaciones_estudiante(self, estudiante_id: uuid.UUID, *, seccion_id=None):
        nombre_curso = "Matemática" if estudiante_id == self._est1 else "Ciencia y Tecnología"
        return CalificacionesEstudianteOut(
            trimestre_actual=3,
            estado_trimestre="En Evaluación",
            cursos=[
                CursoCalificacionesOut(
                    asignatura_id=self._asig_id,
                    nombre=nombre_curso,
                    docente="Prof. Julio Gamboa",
                    competencias=[CompetenciaNivelOut(nombre="C1", trimestres=["A", "A", "AD"])],
                    conclusiones=[],
                    calificativos_publicados=[],
                )
            ],
        )

    def listar_actividades_estudiante(self, estudiante_id: uuid.UUID, *, seccion_id=None):
        return ListaActividadesOut(
            pendientes=2,
            vencen_pronto=1,
            actividades=[
                ActividadOut(
                    id=f"act-{i}",
                    tipo="trabajo",
                    titulo=f"Actividad {i}",
                    curso="Matemática",
                    asignada="11 nov",
                    fecha_entrega="18 nov",
                    estado="pendiente",
                    urgente=i == 1,
                    competencia="C1",
                    capacidad="Cap1",
                )
                for i in range(1, 4)
            ],
        )

    def listar_mensajes_estudiante(self, actor, *, estudiante_id: uuid.UUID, seccion_id=None):
        return ListaMensajesOut(
            sin_leer=1,
            mensajes=[
                MensajeOut(
                    id=f"msg-{estudiante_id}",
                    tipo="Tarea",
                    remitente="Prof. Julio Gamboa",
                    curso="Matemática",
                    asunto=f"Mensaje para {estudiante_id}",
                    fecha="12 nov",
                    fecha_larga="12 nov",
                    destinatarios="Individual",
                    cuerpo="Detalle del comunicado.",
                    no_leido=True,
                    lectura_confirmada=False,
                    respuestas=[],
                )
            ],
        )

    def resumen_avance_seccion(self, seccion_id: uuid.UUID, trimestre_id: uuid.UUID):
        return {
            "actividades_publicadas": 4,
            "niveles_confirmados": 10,
            "competencias_confirmadas": 1,
            "observaciones_total": 2,
        }


class _AsistenciaSeguimientoFalsa:
    def obtener_asistencia_mensual(self, estudiante_id: uuid.UUID, *, mes: int, anio: int):
        return AsistenciaMesOut(
            estudiante_id=str(estudiante_id),
            mes=mes,
            anio=anio,
            seccion="3.° B",
            kpis=KpisAsistenciaOut(porcentaje="95%", presentes=19, tardanzas=1, faltas=0, justificadas=0),
            dias=[],
            incidencias=[],
        )


class _MatriculasSeguimientoFalsa:
    def __init__(self, mapa):
        self._mapa = mapa

    def listar_estudiantes_activos_seccion(self, seccion_id: uuid.UUID):
        return list(self._mapa.get(seccion_id, []))


class _ContextoFalso:
    def __init__(self, mapa):
        self._mapa = mapa

    def contexto_estudiantes(self, sesion, estudiante_ids):
        return {e: self._mapa[e] for e in estudiante_ids if e in self._mapa}

    def secciones_de_docente(self, sesion, personal_id):
        return []


def _actor(rol: str) -> UsuarioAutenticado:
    return UsuarioAutenticado(
        id=uuid.uuid4(),
        rol=rol,
        documento="40871256",
        version_sesion=0,
        inicio_sesion=datetime(2026, 11, 15, 8, 0, tzinfo=UTC),
        csrf="csrf",
    )


def _armar():
    tutor_id = uuid.uuid4()
    est1_id, est2_id = uuid.uuid4(), uuid.uuid4()
    inst = _InstitucionSeguimientoFalsa(tutor_id)
    repo = RepoSeguimientoFalso()
    servicio = ServicioSeguimiento(
        repo,
        institucion=inst,
        matriculas=_MatriculasSeguimientoFalsa(
            {
                inst.sec1_id: [
                    EstudianteActivoSeccion(est1_id, "Luis Ángel Quispe Huamán", "72458193", "05123487210042")
                ],
                inst.sec2_id: [EstudianteActivoSeccion(est2_id, "Sofía Quispe Huamán", "78120046", "05123487210187")],
            }
        ),
        evaluacion=_EvaluacionSeguimientoFalsa(est1_id, est2_id),
        asistencia=_AsistenciaSeguimientoFalsa(),
        contexto_escolar=_ContextoFalso(
            {
                est1_id: ContextoEstudiante("3.° B", "Julio Gamboa"),
                est2_id: ContextoEstudiante("1.° A", "Otro Tutor"),
            }
        ),
        reloj=lambda: datetime(2026, 11, 15, 12, 0, tzinfo=UTC),
    )
    return servicio, repo, inst, tutor_id, est1_id, est2_id


def test_composicion_multi_hijo_por_uuid_real_cursor_y_ultima_visita():
    servicio, repo, _, _, est1_id, est2_id = _armar()
    apoderado = _actor("apoderado")

    inicio1 = servicio.obtener_inicio_apoderado(apoderado, apoderado_id=str(apoderado.id), estudiante_id=est1_id)
    inicio2 = servicio.obtener_inicio_apoderado(apoderado, apoderado_id=str(apoderado.id), estudiante_id=est2_id)
    assert inicio1.grado_seccion == "3.° B"
    assert inicio2.grado_seccion == "1.° A"
    assert inicio1.estudiante_id != inicio2.estudiante_id

    est_actor = _actor("estudiante")
    pag1 = servicio.obtener_inicio_estudiante(est_actor, estudiante_id=est1_id, cursor=None, limite=2)
    assert len(pag1.novedades) == 2
    assert pag1.siguiente_cursor is not None

    pag2 = servicio.obtener_inicio_estudiante(est_actor, estudiante_id=est1_id, cursor=pag1.siguiente_cursor, limite=2)
    assert len(pag2.novedades) >= 1
    assert {n.id for n in pag1.novedades}.isdisjoint({n.id for n in pag2.novedades})

    marcado = servicio.marcar_novedades_vistas(est_actor, estudiante_id=est1_id)
    assert marcado.visto is True
    assert repo.obtener_ultima_visita(est_actor.id, est1_id) is not None


def test_avance_por_seccion_rf31_alcance_direccion_secretaria_tutor_y_403():
    servicio, _, inst, tutor_id, _, _ = _armar()

    dir_lista = servicio.listar_avance_secciones(_actor("direccion"), personal_id=None)
    sec_lista = servicio.listar_avance_secciones(_actor("secretariaAcademica"), personal_id=None)
    assert dir_lista.total_secciones == 2
    assert sec_lista.total_secciones == 2

    # Docente tutor solo ve su sección tutorada (sec1), y recibe 403 en sec2
    tutor_lista = servicio.listar_avance_secciones(_actor("docente"), personal_id=tutor_id)
    assert [s.seccion_id for s in tutor_lista.secciones] == [str(inst.sec1_id)]


def test_listar_secciones_docente_devuelve_asignatura_especifica_por_seccion():
    servicio, _, inst, tutor_id, _, _ = _armar()
    asig_primaria_id = uuid.uuid4()
    asig_primaria = InfoAsignaturaCneb(
        id=asig_primaria_id,
        nombre="Personal Social",
        nivel="Primaria",
        competencias=(
            InfoCompetenciaCneb(uuid.uuid4(), asig_primaria_id, "PS1", "Construye su identidad", False, ()),
        ),
    )
    inst.listar_secciones_de_docente_info = lambda _pid: [inst.sec2, inst.sec1]
    inst.obtener_asignatura_docente_en_seccion = (
        lambda _pid, sid: asig_primaria if sid == inst.sec2_id else inst.asig
    )

    lista = servicio.listar_secciones_docente(personal_id=tutor_id)
    por_id = {s.seccion_id: s for s in lista.secciones}

    assert por_id[str(inst.sec2_id)].asignatura == "Personal Social"
    assert por_id[str(inst.sec1_id)].asignatura == "Matemática"

    det_ok = servicio.obtener_detalle_avance_seccion(_actor("docente"), personal_id=tutor_id, seccion_id=inst.sec1_id)
    assert det_ok.resumen.porcentaje_avance_cierre == 50

    with pytest.raises(SeccionSinAlcanceError):
        servicio.obtener_detalle_avance_seccion(_actor("docente"), personal_id=tutor_id, seccion_id=inst.sec2_id)

    with pytest.raises(SeccionSinAlcanceError):
        servicio.listar_avance_secciones(_actor("auxiliar"), personal_id=uuid.uuid4())


def test_estudiante_retirado_ve_historial_sin_pendientes_ni_actividades_posteriores():
    from app.modules.evaluacion.schemas import CalificativoPublicadoOut

    tutor_id = uuid.uuid4()
    mateo_id = uuid.uuid4()
    sin_sec_id = uuid.uuid4()
    sec_3c_id = uuid.uuid4()
    inst = _InstitucionSeguimientoFalsa(tutor_id)
    fecha_retiro = datetime(2026, 6, 15, 12, 0, tzinfo=UTC)

    class _EvalRetirado:
        def obtener_calificaciones_estudiante(self, estudiante_id: uuid.UUID, *, seccion_id=None):
            if estudiante_id == sin_sec_id:
                return CalificacionesEstudianteOut(
                    trimestre_actual=3,
                    estado_trimestre="En Evaluación",
                    cursos=[
                        CursoCalificacionesOut(
                            asignatura_id=str(inst.asig_id),
                            nombre="Matemática",
                            docente="Docente asignado",
                            competencias=[CompetenciaNivelOut(nombre="C1", trimestres=["—", "—", "—"])],
                            conclusiones=[],
                            calificativos_publicados=[],
                        )
                    ],
                )
            return CalificacionesEstudianteOut(
                trimestre_actual=3,
                estado_trimestre="En Evaluación",
                cursos=[
                    CursoCalificacionesOut(
                        asignatura_id=str(inst.asig_id),
                        nombre="Matemática",
                        docente="Prof. Julio Gamboa",
                        competencias=[CompetenciaNivelOut(nombre="C1", trimestres=["A", "—", "—"])],
                        conclusiones=[],
                        calificativos_publicados=[
                            CalificativoPublicadoOut(
                                id="ev-1",
                                tipo="trabajo",
                                titulo="Práctica previa al retiro",
                                fecha="10 jun",
                                competencia="C1",
                                nivel="A",
                                comentario="Buen trabajo",
                            )
                        ],
                    )
                ],
            )

        def listar_actividades_estudiante(self, estudiante_id: uuid.UUID, *, seccion_id=None):
            return ListaActividadesOut(
                pendientes=1,
                vencen_pronto=1,
                actividades=[
                    ActividadOut(
                        id="act-antes",
                        tipo="trabajo",
                        titulo="Práctica previa al retiro",
                        curso="Matemática",
                        asignada="10 jun",
                        fecha_entrega="12 jun",
                        estado="calificado",
                        urgente=False,
                        competencia="C1",
                        capacidad="Cap1",
                        nivel="A",
                        publicada_en=datetime(2026, 6, 10, 10, 0, tzinfo=UTC),
                    ),
                    ActividadOut(
                        id="act-despues",
                        tipo="trabajo",
                        titulo="Trabajo publicado tras retiro",
                        curso="Matemática",
                        asignada="20 jun",
                        fecha_entrega="25 jun",
                        estado="pendiente",
                        urgente=True,
                        competencia="C1",
                        capacidad="Cap1",
                        publicada_en=datetime(2026, 6, 20, 10, 0, tzinfo=UTC),
                    ),
                ],
            )

        def listar_mensajes_estudiante(self, actor, *, estudiante_id: uuid.UUID, seccion_id=None):
            return ListaMensajesOut(sin_leer=0, mensajes=[])

    servicio = ServicioSeguimiento(
        RepoSeguimientoFalso(),
        institucion=inst,
        matriculas=_MatriculasSeguimientoFalsa({}),
        evaluacion=_EvalRetirado(),
        asistencia=_AsistenciaSeguimientoFalsa(),
        contexto_escolar=_ContextoFalso(
            {
                mateo_id: ContextoEstudiante(
                    grado_seccion="3.° C",
                    tutor="Julio Gamboa",
                    seccion_id=sec_3c_id,
                    estado_matricula="retirado",
                    fecha_cambio_estado=fecha_retiro,
                ),
                sin_sec_id: ContextoEstudiante(
                    grado_seccion="Sin sección · 1.° de Secundaria",
                    tutor="",
                    seccion_id=None,
                    estado_matricula="activo",
                    fecha_cambio_estado=None,
                ),
            }
        ),
        reloj=lambda: datetime(2026, 6, 22, 12, 0, tzinfo=UTC),
    )

    # Cursos de Mateo (Retirado): muestra 3.° C, estado Retirado, sus calificaciones, 0 pendientes
    cursos_mateo = servicio.listar_cursos_estudiante(mateo_id)
    assert cursos_mateo.grado_seccion == "3.° C"
    assert cursos_mateo.estado_escolar == "Retirado"
    assert cursos_mateo.total_pendientes == 0
    assert len(cursos_mateo.cursos) == 1
    assert cursos_mateo.cursos[0].pendientes == 0

    # Inicio de Mateo: muestra 3.° C, estado Retirado, sin pendientes ni novedad posterior al retiro
    inicio_mateo = servicio.obtener_inicio_estudiante(_actor("estudiante"), estudiante_id=mateo_id)
    assert inicio_mateo.grado_seccion == "3.° C"
    assert inicio_mateo.estado_escolar == "Retirado"
    assert inicio_mateo.proximas_entregas == []
    assert all("tras retiro" not in n.titulo for n in inicio_mateo.novedades)
    kpi_pend = next(k for k in inicio_mateo.kpis if k.clave == "pendientes")
    assert kpi_pend.valor == "0"

    # Inicio del apoderado de Mateo: estado Retirado, sin entregas pendientes posteriores al retiro
    apoderado = _actor("apoderado")
    inicio_apo = servicio.obtener_inicio_apoderado(
        apoderado, apoderado_id=str(apoderado.id), estudiante_id=mateo_id
    )
    assert inicio_apo.grado_seccion == "3.° C"
    assert inicio_apo.estado_escolar == "Retirado"
    assert inicio_apo.pendientes_total == 0
    assert inicio_apo.proximas_entregas == []

    # Estudiante en pool Sin sección sin calificaciones previas: no ve cursos de secciones ajenas
    cursos_sin_sec = servicio.listar_cursos_estudiante(sin_sec_id)
    assert "Sin sección" in cursos_sin_sec.grado_seccion
    assert cursos_sin_sec.cursos == []
    assert cursos_sin_sec.total_pendientes == 0
