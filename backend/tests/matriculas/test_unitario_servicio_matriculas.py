# Spec: matriculas · Requirement: Persistencia de nómina vigente y permisos de Secretaría Académica (RF21, RF18, AC04)
"""Pruebas unitarias de ServicioMatriculas, OcupacionMatriculasBD y ContextoEscolarBD sin BD."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from app.core.ocupacion import ContextoEstudiante
from app.modules.identidad.service import UsuarioAutenticado
from app.modules.matriculas.exceptions import (
    AsignacionGradoIncompatibleError,
    MatriculaNoEncontradaError,
    MovimientoSeccionInvalidoError,
    PermisoMatriculaDenegadoError,
)
from app.modules.matriculas.service import (
    ContextoEscolarBD,
    OcupacionMatriculasBD,
    ServicioMatriculas,
)


def _actor(rol: str = "secretariaAcademica", documento: str = "41223344") -> UsuarioAutenticado:
    return UsuarioAutenticado(
        id=uuid.uuid4(),
        rol=rol,
        documento=documento,
        version_sesion=1,
        inicio_sesion=datetime.now(UTC),
        csrf="csrf-prueba",
    )


@dataclass
class _MatriculaFalsa:
    id: uuid.UUID
    estudianteId: uuid.UUID
    anioLectivoId: uuid.UUID
    seccionId: uuid.UUID | None
    nivel: str
    grado: int
    estado: str = "activo"
    observacion: str | None = None


@dataclass
class _InfoSeccionFalsa:
    id: uuid.UUID
    nivel: str
    grado: int
    letra: str
    nombre: str
    tutor_nombre: str


@dataclass
class _InfoEstudianteFalsa:
    estudiante_id: uuid.UUID
    nombre_completo: str
    documento: str
    codigo_siagie: str
    apoderado_principal: str


class _RepoMatriculasFalso:
    def __init__(self, matriculas: list[_MatriculaFalsa] | None = None) -> None:
        self.items: list[_MatriculaFalsa] = list(matriculas or [])
        self.guardadas: list[_MatriculaFalsa] = []

    def listar_pool(self, anio_lectivo_id: uuid.UUID) -> list[_MatriculaFalsa]:
        return [m for m in self.items if m.anioLectivoId == anio_lectivo_id and m.seccionId is None]

    def listar_por_seccion(self, seccion_id: uuid.UUID) -> list[_MatriculaFalsa]:
        return [m for m in self.items if m.seccionId == seccion_id]

    def obtener_por_estudiante_y_anio(
        self, estudiante_id: uuid.UUID, anio_lectivo_id: uuid.UUID
    ) -> _MatriculaFalsa | None:
        return next(
            (m for m in self.items if m.estudianteId == estudiante_id and m.anioLectivoId == anio_lectivo_id),
            None,
        )

    def obtener_activas_por_estudiantes(
        self, estudiante_ids: list[uuid.UUID], anio_lectivo_id: uuid.UUID
    ) -> list[_MatriculaFalsa]:
        ids = set(estudiante_ids)
        return [
            m
            for m in self.items
            if m.estudianteId in ids and m.anioLectivoId == anio_lectivo_id and m.estado == "activo"
        ]

    def contar_en_seccion(self, seccion_id: uuid.UUID) -> int:
        return sum(1 for m in self.items if m.seccionId == seccion_id)

    def contar_por_secciones(self, seccion_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
        return {sid: self.contar_en_seccion(sid) for sid in seccion_ids}

    def guardar(self, matricula: _MatriculaFalsa) -> _MatriculaFalsa:
        if matricula not in self.items:
            self.items.append(matricula)
        self.guardadas.append(matricula)
        return matricula


class _InstitucionFalsa:
    def __init__(
        self,
        anio_id: uuid.UUID | None,
        secciones: list[_InfoSeccionFalsa],
        secciones_docente: dict[uuid.UUID, list[str]] | None = None,
    ) -> None:
        self._anio_id = anio_id
        self._secciones = {s.id: s for s in secciones}
        self._secciones_docente = secciones_docente or {}

    def obtener_anio_vigente(self):
        return SimpleNamespace(id=self._anio_id) if self._anio_id is not None else None

    def buscar_anio_vigente(self):
        return self.obtener_anio_vigente()

    def obtener_info_seccion(self, seccion_id: uuid.UUID) -> _InfoSeccionFalsa | None:
        return self._secciones.get(seccion_id)

    def listar_info_secciones_grado(
        self, anio_lectivo_id: uuid.UUID, nivel_etiqueta: str, grado: int
    ) -> list[_InfoSeccionFalsa]:
        del anio_lectivo_id
        return [s for s in self._secciones.values() if s.nivel == nivel_etiqueta and s.grado == grado]

    def obtener_info_secciones_por_ids(self, seccion_ids: list[uuid.UUID]) -> dict[uuid.UUID, _InfoSeccionFalsa]:
        return {sid: self._secciones[sid] for sid in seccion_ids if sid in self._secciones}

    def secciones_de_docente(self, personal_id: uuid.UUID) -> list[str]:
        return self._secciones_docente.get(personal_id, [])


class _PersonasFalso:
    def __init__(self, estudiantes: dict[uuid.UUID, _InfoEstudianteFalsa]) -> None:
        self._estudiantes = estudiantes

    def datos_estudiantes(self, estudiante_ids: list[uuid.UUID]) -> dict[uuid.UUID, _InfoEstudianteFalsa]:
        return {eid: self._estudiantes[eid] for eid in estudiante_ids if eid in self._estudiantes}


class _AuditoriaFalsa:
    def __init__(self) -> None:
        self.eventos: list[dict] = []

    def registrar(self, **kwargs) -> None:
        self.eventos.append(kwargs)


def _escenario():
    anio_id = uuid.uuid4()
    sec_1p = _InfoSeccionFalsa(
        id=uuid.uuid4(), nivel="Secundaria", grado=1, letra="P", nombre="1.° P", tutor_nombre="Ana Salazar"
    )
    sec_3a = _InfoSeccionFalsa(
        id=uuid.uuid4(), nivel="Secundaria", grado=3, letra="A", nombre="3.° A", tutor_nombre="Luis Paredes"
    )
    sec_3b = _InfoSeccionFalsa(
        id=uuid.uuid4(), nivel="Secundaria", grado=3, letra="B", nombre="3.° B", tutor_nombre="Julio Gamboa"
    )

    est_pool_1 = uuid.uuid4()
    est_pool_4 = uuid.uuid4()
    est_3b_z = uuid.uuid4()
    est_3b_a = uuid.uuid4()

    matriculas = [
        _MatriculaFalsa(
            id=uuid.uuid4(),
            estudianteId=est_pool_1,
            anioLectivoId=anio_id,
            seccionId=None,
            nivel="secundaria",
            grado=1,
            observacion="Va a 1.° de Secundaria · Traslado",
        ),
        _MatriculaFalsa(
            id=uuid.uuid4(),
            estudianteId=est_pool_4,
            anioLectivoId=anio_id,
            seccionId=None,
            nivel="secundaria",
            grado=4,
            observacion=None,
        ),
        _MatriculaFalsa(
            id=uuid.uuid4(),
            estudianteId=est_3b_z,
            anioLectivoId=anio_id,
            seccionId=sec_3b.id,
            nivel="secundaria",
            grado=3,
            estado="activo",
        ),
        _MatriculaFalsa(
            id=uuid.uuid4(),
            estudianteId=est_3b_a,
            anioLectivoId=anio_id,
            seccionId=sec_3b.id,
            nivel="secundaria",
            grado=3,
            estado="trasladado",
        ),
    ]
    estudiantes = {
        est_pool_1: _InfoEstudianteFalsa(
            estudiante_id=est_pool_1,
            nombre_completo="Prado Infanzón, Thiago",
            documento="74500111",
            codigo_siagie="05121048291001",
            apoderado_principal="Prado, Teresa",
        ),
        est_pool_4: _InfoEstudianteFalsa(
            estudiante_id=est_pool_4,
            nombre_completo="Torres Ore, Josué",
            documento="74500222",
            codigo_siagie="05121048291005",
            apoderado_principal="Torres, Marcos",
        ),
        est_3b_z: _InfoEstudianteFalsa(
            estudiante_id=est_3b_z,
            nombre_completo="Quispe Huamán, Luis",
            documento="72458193",
            codigo_siagie="05123487210042",
            apoderado_principal="Huamán Ccori, Rosa",
        ),
        est_3b_a: _InfoEstudianteFalsa(
            estudiante_id=est_3b_a,
            nombre_completo="Alarcón Medina, Camila",
            documento="73011254",
            codigo_siagie="05123487210041",
            apoderado_principal="Alarcón, Juana",
        ),
    }

    repo = _RepoMatriculasFalso(matriculas)
    institucion = _InstitucionFalsa(anio_id, [sec_1p, sec_3a, sec_3b])
    personas = _PersonasFalso(estudiantes)
    auditoria = _AuditoriaFalsa()
    servicio = ServicioMatriculas(
        repositorio=repo,
        institucion=institucion,
        personas=personas,
        auditoria=auditoria,
        resolver_nombre_actor=lambda actor: "Elena Vargas Quispe",
    )
    return SimpleNamespace(
        servicio=servicio,
        repo=repo,
        institucion=institucion,
        personas=personas,
        auditoria=auditoria,
        anio_id=anio_id,
        sec_1p=sec_1p,
        sec_3a=sec_3a,
        sec_3b=sec_3b,
        est_pool_1=est_pool_1,
        est_pool_4=est_pool_4,
        est_3b_z=est_3b_z,
        est_3b_a=est_3b_a,
    )


def test_listar_pool_sin_seccion_devuelve_estudiantes_ordenados_y_nota_por_defecto() -> None:
    esc = _escenario()
    salida = esc.servicio.listar_pool_sin_seccion(_actor("secretariaAcademica"))

    assert salida.total == 2
    assert [e.nombre for e in salida.estudiantes] == [
        "Prado Infanzón, Thiago",
        "Torres Ore, Josué",
    ]
    assert salida.estudiantes[0].nivel == "Secundaria"
    assert salida.estudiantes[0].nota == "Va a 1.° de Secundaria · Traslado"
    assert salida.estudiantes[1].nota == "Va a 4.° de Secundaria"


def test_listar_nomina_seccion_ordena_alfabeticamente_y_completa_resumen_real() -> None:
    esc = _escenario()
    nomina = esc.servicio.listar_nomina_seccion(_actor("administrador"), esc.sec_3b.id)

    assert nomina.seccion_nombre == "3.° B"
    assert nomina.nivel == "Secundaria"
    assert nomina.grado == 3
    assert nomina.total == 2
    assert [op.etiqueta for op in nomina.opciones_movimiento] == ["Mover a 3.° A"]
    assert [e.nombre for e in nomina.estudiantes] == [
        "Alarcón Medina, Camila",
        "Quispe Huamán, Luis",
    ]
    primero = nomina.estudiantes[0]
    assert primero.estado == "Trasladado"
    assert primero.resumen.codigo_siagie == "05123487210041"
    assert primero.resumen.dni == "73011254"
    assert primero.resumen.apoderado == "Alarcón, Juana"
    assert primero.resumen.tutor == "Julio Gamboa"
    assert primero.resumen.asistencia_pct == 100
    assert primero.resumen.pendientes == 0
    assert primero.resumen.observaciones == 0
    assert primero.resumen.areas == []


def test_asignar_desde_pool_valido_actualiza_matricula_y_audita() -> None:
    esc = _escenario()
    actor = _actor("secretariaAcademica")

    nomina = esc.servicio.asignar_desde_pool(
        actor, estudiante_id=esc.est_pool_1, seccion_id=esc.sec_1p.id, ip="181.65.22.14"
    )

    assert nomina.seccion_id == str(esc.sec_1p.id)
    assert nomina.total == 1
    asignado = nomina.estudiantes[0]
    assert asignado.id == str(esc.est_pool_1)
    assert asignado.estado == "Activo"
    assert asignado.resumen.tutor == "Ana Salazar"
    matricula = esc.repo.obtener_por_estudiante_y_anio(esc.est_pool_1, esc.anio_id)
    assert matricula is not None
    assert matricula.seccionId == esc.sec_1p.id
    assert len(esc.repo.guardadas) == 1
    assert esc.auditoria.eventos == [
        {
            "tipo": "Asignación",
            "entidad": "Prado Infanzón, Thiago",
            "antes": "Sin sección",
            "despues": "1.° P",
            "usuario": "Elena Vargas Quispe",
            "rol": "Secretaría Académica",
            "ip": "181.65.22.14",
            "usuario_id": actor.id,
            "entidad_id": matricula.id,
        }
    ]


def test_asignar_desde_pool_rechaza_422_por_grado_incompatible_sin_mutar() -> None:
    esc = _escenario()

    with pytest.raises(AsignacionGradoIncompatibleError) as exc_info:
        esc.servicio.asignar_desde_pool(
            _actor(), estudiante_id=esc.est_pool_4, seccion_id=esc.sec_1p.id, ip="127.0.0.1"
        )

    assert exc_info.value.estado_http == 422
    assert esc.repo.guardadas == []
    assert esc.auditoria.eventos == []


def test_asignar_desde_pool_rechaza_404_si_no_esta_en_pool() -> None:
    esc = _escenario()

    with pytest.raises(MatriculaNoEncontradaError):
        esc.servicio.asignar_desde_pool(
            _actor(), estudiante_id=esc.est_3b_z, seccion_id=esc.sec_3a.id, ip="127.0.0.1"
        )


def test_mover_estudiante_entre_secciones_y_retirar_al_pool() -> None:
    esc = _escenario()
    actor = _actor("secretariaAcademica")

    mov = esc.servicio.mover_estudiante(
        actor,
        estudiante_id=esc.est_3b_z,
        seccion_origen_id=esc.sec_3b.id,
        seccion_destino_id=str(esc.sec_3a.id),
        ip="10.0.0.5",
    )
    assert mov.seccion_destino_id == str(esc.sec_3a.id)
    assert esc.auditoria.eventos[-1]["antes"] == "3.° B"
    assert esc.auditoria.eventos[-1]["despues"] == "3.° A"

    retiro = esc.servicio.mover_estudiante(
        actor,
        estudiante_id=esc.est_3b_z,
        seccion_origen_id=esc.sec_3a.id,
        seccion_destino_id="__pool",
        ip="10.0.0.5",
    )
    assert retiro.seccion_destino_id == "__pool"
    matricula = esc.repo.obtener_por_estudiante_y_anio(esc.est_3b_z, esc.anio_id)
    assert matricula is not None
    assert matricula.seccionId is None
    assert matricula.observacion == "Va a 3.° de Secundaria · retirado de 3.° A"
    assert esc.auditoria.eventos[-1]["antes"] == "3.° A"
    assert esc.auditoria.eventos[-1]["despues"] == "Sin sección"


def test_mover_estudiante_rechaza_422_misma_seccion_u_otro_grado() -> None:
    esc = _escenario()

    with pytest.raises(MovimientoSeccionInvalidoError):
        esc.servicio.mover_estudiante(
            _actor(),
            estudiante_id=esc.est_3b_z,
            seccion_origen_id=esc.sec_3b.id,
            seccion_destino_id=str(esc.sec_3b.id),
            ip="127.0.0.1",
        )
    with pytest.raises(MovimientoSeccionInvalidoError):
        esc.servicio.mover_estudiante(
            _actor(),
            estudiante_id=esc.est_3b_z,
            seccion_origen_id=esc.sec_3b.id,
            seccion_destino_id=str(esc.sec_1p.id),
            ip="127.0.0.1",
        )
    assert esc.auditoria.eventos == []


def test_cambiar_estado_actualiza_bd_y_audita() -> None:
    esc = _escenario()
    actor = _actor("administrador")

    nomina = esc.servicio.cambiar_estado(
        actor,
        estudiante_id=esc.est_3b_z,
        seccion_id=esc.sec_3b.id,
        estado="Trasladado",
        ip="181.65.22.14",
    )

    actualizado = next(e for e in nomina.estudiantes if e.id == str(esc.est_3b_z))
    assert actualizado.estado == "Trasladado"
    matricula = esc.repo.obtener_por_estudiante_y_anio(esc.est_3b_z, esc.anio_id)
    assert matricula is not None
    assert matricula.estado == "trasladado"
    assert esc.auditoria.eventos[-1]["entidad"] == "Quispe Huamán, Luis · 3.° B"
    assert esc.auditoria.eventos[-1]["antes"] == "Activo"
    assert esc.auditoria.eventos[-1]["despues"] == "Trasladado"


def test_cambiar_estado_rechaza_404_si_estudiante_no_pertenece_a_seccion() -> None:
    esc = _escenario()

    with pytest.raises(MatriculaNoEncontradaError):
        esc.servicio.cambiar_estado(
            _actor(),
            estudiante_id=esc.est_3b_z,
            seccion_id=esc.sec_3a.id,
            estado="Retirado",
            ip="127.0.0.1",
        )


@pytest.mark.parametrize("rol", ["direccion", "docente", "auxiliar", "apoderado", "estudiante"])
def test_rechaza_403_para_roles_sin_permiso_en_todas_las_operaciones(rol: str) -> None:
    esc = _escenario()
    actor = _actor(rol)

    with pytest.raises(PermisoMatriculaDenegadoError):
        esc.servicio.listar_pool_sin_seccion(actor)
    with pytest.raises(PermisoMatriculaDenegadoError):
        esc.servicio.listar_nomina_seccion(actor, esc.sec_3b.id)
    with pytest.raises(PermisoMatriculaDenegadoError):
        esc.servicio.asignar_desde_pool(actor, estudiante_id=esc.est_pool_1, seccion_id=esc.sec_1p.id, ip="127.0.0.1")
    with pytest.raises(PermisoMatriculaDenegadoError):
        esc.servicio.mover_estudiante(
            actor,
            estudiante_id=esc.est_3b_z,
            seccion_origen_id=esc.sec_3b.id,
            seccion_destino_id=str(esc.sec_3a.id),
            ip="127.0.0.1",
        )
    with pytest.raises(PermisoMatriculaDenegadoError):
        esc.servicio.cambiar_estado(
            actor, estudiante_id=esc.est_3b_z, seccion_id=esc.sec_3b.id, estado="Retirado", ip="127.0.0.1"
        )


def test_ocupacion_matriculas_bd_delega_en_repositorio(monkeypatch) -> None:
    sec_1 = uuid.uuid4()
    sec_2 = uuid.uuid4()
    repo_falso = _RepoMatriculasFalso(
        [
            _MatriculaFalsa(uuid.uuid4(), uuid.uuid4(), uuid.uuid4(), sec_1, "secundaria", 1),
            _MatriculaFalsa(uuid.uuid4(), uuid.uuid4(), uuid.uuid4(), sec_1, "secundaria", 1),
        ]
    )
    monkeypatch.setattr("app.modules.matriculas.service.RepositorioMatriculasBD", lambda _sesion: repo_falso)

    ocupacion = OcupacionMatriculasBD()
    assert ocupacion.contar_en_seccion(None, sec_1) == 2  # type: ignore[arg-type]
    assert ocupacion.contar_por_secciones(None, [sec_1, sec_2]) == {sec_1: 2, sec_2: 0}  # type: ignore[arg-type]


def test_contexto_escolar_bd_con_y_sin_fabrica_institucion(monkeypatch) -> None:
    sin_fabrica = ContextoEscolarBD()
    assert sin_fabrica.contexto_estudiantes(None, [uuid.uuid4()]) == {}  # type: ignore[arg-type]
    assert sin_fabrica.secciones_de_docente(None, uuid.uuid4()) == []  # type: ignore[arg-type]

    esc = _escenario()
    docente_id = uuid.uuid4()
    esc.institucion._secciones_docente[docente_id] = ["3.° B (Matemática)"]
    monkeypatch.setattr("app.modules.matriculas.service.RepositorioMatriculasBD", lambda _sesion: esc.repo)

    contexto = ContextoEscolarBD(crear_institucion=lambda _sesion: esc.institucion)
    res_est = contexto.contexto_estudiantes(None, [esc.est_3b_z, esc.est_3b_a, esc.est_pool_1])  # type: ignore[arg-type]
    # Solo est_3b_z tiene matrícula activa con sección (est_3b_a está trasladado; est_pool_1 sin sección)
    assert res_est == {
        esc.est_3b_z: ContextoEstudiante(grado_seccion="3.° B", tutor="Julio Gamboa"),
    }
    assert contexto.secciones_de_docente(None, docente_id) == ["3.° B (Matemática)"]  # type: ignore[arg-type]
