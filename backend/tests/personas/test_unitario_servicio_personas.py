# Spec: personas · Requirement: Consulta filtrable y gestión de alta/edición de cuentas por DNI (RF04, RF14, RF18, AC04)
# Spec: personas · Requirement: Restablecimiento de contraseña y bloqueo o desbloqueo de cuentas (RF14, RF18, AC04)
"""Pruebas unitarias del service de personas con dobles de repository, identidad y auditoría (sin BD)."""

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime

import pytest

from app.core.ocupacion import ContextoEstudiante, registrar_contexto_escolar
from app.modules.identidad.service import ResumenCuenta, UsuarioAutenticado
from app.modules.personas.exceptions import (
    CuentaDuplicadaError,
    CuentaPersonaNoEncontradaError,
    DatosCuentaInvalidosError,
    DatosVinculoInvalidosError,
    FichaEstudianteConflictoError,
    OperacionCuentaProtegidaError,
    PermisoCuentaDenegadoError,
    VinculoConflictoError,
)
from app.modules.personas.service import EstudianteBasico, InfoEstudiante, ServicioPersonas

AHORA = datetime(2026, 11, 20, 15, 0, tzinfo=UTC)
IP = "181.65.22.14"


@dataclass
class PersonaFalsa:
    usuarioId: uuid.UUID | None
    documento: str
    nombres: str
    apellidos: str
    creadoEn: datetime = AHORA
    id: uuid.UUID = field(default_factory=uuid.uuid4)


@dataclass
class EstudianteFalso:
    personaId: uuid.UUID
    codigoSiagie: str
    id: uuid.UUID = field(default_factory=uuid.uuid4)


@dataclass
class VinculoFalso:
    apoderadoId: uuid.UUID
    estudianteId: uuid.UUID
    parentesco: str | None = None
    esPrincipal: bool = False
    id: uuid.UUID = field(default_factory=uuid.uuid4)


class RepositorioFalso:
    def __init__(self) -> None:
        self.personas: dict[uuid.UUID, PersonaFalsa] = {}
        self.personal: dict[uuid.UUID, tuple[str, bool]] = {}
        self.menores: dict[uuid.UUID, int] = {}
        self.estudiantes: dict[uuid.UUID, EstudianteFalso] = {}
        self.apoderados_principales: dict[uuid.UUID, str] = {}
        self.vinculos: list[VinculoFalso] = []

    def listar_cuentas(self):
        return [p for p in self.personas.values() if p.usuarioId is not None]

    def obtener(self, persona_id):
        return self.personas.get(persona_id)

    def persona_de_usuario(self, usuario_id):
        return next((p for p in self.personas.values() if p.usuarioId == usuario_id), None)

    def documento_registrado(self, documento, excluir_persona_id=None):
        return any(p.documento == documento and p.id != excluir_persona_id for p in self.personas.values())

    def crear_persona(self, usuario_id, documento, nombres, apellidos):
        persona = PersonaFalsa(usuarioId=usuario_id, documento=documento, nombres=nombres, apellidos=apellidos)
        self.personas[persona.id] = persona
        return persona

    def actualizar_persona(self, persona_id, *, documento, nombres, apellidos):
        persona = self.personas[persona_id]
        persona.documento, persona.nombres, persona.apellidos = documento, nombres, apellidos

    def asegurar_personal(self, persona_id, cargo):
        self.personal[persona_id] = (cargo, True)

    def desactivar_personal(self, persona_id):
        if persona_id in self.personal:
            self.personal[persona_id] = (self.personal[persona_id][0], False)

    def contar_menores(self, persona_ids):
        return {persona_id: self.menores.get(persona_id, 0) for persona_id in persona_ids}

    def registrar_estudiante(
        self, persona_id: uuid.UUID, codigo_siagie: str, apoderado: str | None = None
    ) -> EstudianteFalso:
        est = EstudianteFalso(personaId=persona_id, codigoSiagie=codigo_siagie)
        self.estudiantes[persona_id] = est
        if apoderado is not None:
            self.apoderados_principales[est.id] = apoderado
        return est

    def obtener_estudiantes_de_personas(self, persona_ids):
        return {pid: self.estudiantes[pid] for pid in persona_ids if pid in self.estudiantes}

    def obtener_datos_estudiantes(self, estudiante_ids):
        por_id = {est.id: est for est in self.estudiantes.values()}
        resultado = []
        for eid in estudiante_ids:
            est = por_id.get(eid)
            if est is None:
                continue
            persona = self.personas[est.personaId]
            apoderado = self.apoderados_principales.get(est.id, "Sin apoderado vinculado")
            resultado.append((est, persona, apoderado))
        return resultado

    def estudiante_por_persona(self, persona_id: uuid.UUID) -> EstudianteFalso | None:
        return self.estudiantes.get(persona_id)

    def estudiante_por_codigo(self, codigo_siagie: str) -> EstudianteFalso | None:
        return next((e for e in self.estudiantes.values() if e.codigoSiagie == codigo_siagie), None)

    def crear_estudiante(self, persona_id: uuid.UUID, codigo_siagie: str) -> EstudianteFalso:
        if any(e.codigoSiagie == codigo_siagie for e in self.estudiantes.values()):
            raise FichaEstudianteConflictoError(f"El código SIAGIE {codigo_siagie} ya pertenece a otro estudiante.")
        est = EstudianteFalso(personaId=persona_id, codigoSiagie=codigo_siagie)
        self.estudiantes[persona_id] = est
        return est

    def listar_personas_estudiante(self) -> list[PersonaFalsa]:
        return [p for p in self.personas.values() if p.usuarioId is not None]

    def obtener_vinculo(self, apoderado_id: uuid.UUID, estudiante_id: uuid.UUID) -> VinculoFalso | None:
        return next(
            (v for v in self.vinculos if v.apoderadoId == apoderado_id and v.estudianteId == estudiante_id),
            None,
        )

    def crear_vinculo(
        self, apoderado_id: uuid.UUID, estudiante_id: uuid.UUID, *, parentesco: str, es_principal: bool
    ) -> VinculoFalso:
        if self.obtener_vinculo(apoderado_id, estudiante_id) is not None:
            raise VinculoConflictoError("Vínculo duplicado.")
        vinculo = VinculoFalso(
            apoderadoId=apoderado_id,
            estudianteId=estudiante_id,
            parentesco=parentesco,
            esPrincipal=es_principal,
        )
        self.vinculos.append(vinculo)
        return vinculo

    def eliminar_vinculo(self, apoderado_id: uuid.UUID, estudiante_id: uuid.UUID) -> bool:
        antes = len(self.vinculos)
        self.vinculos = [
            v for v in self.vinculos if not (v.apoderadoId == apoderado_id and v.estudianteId == estudiante_id)
        ]
        return len(self.vinculos) < antes

    def desmarcar_principales(self, estudiante_id: uuid.UUID) -> None:
        for v in self.vinculos:
            if v.estudianteId == estudiante_id:
                v.esPrincipal = False

    def listar_vinculos_de_apoderado(
        self, apoderado_id: uuid.UUID
    ) -> list[tuple[VinculoFalso, EstudianteFalso, PersonaFalsa]]:
        por_est_id = {e.id: e for e in self.estudiantes.values()}
        filas = [
            (v, por_est_id[v.estudianteId], self.personas[por_est_id[v.estudianteId].personaId])
            for v in self.vinculos
            if v.apoderadoId == apoderado_id and v.estudianteId in por_est_id
        ]
        filas.sort(key=lambda item: (item[2].apellidos, item[2].nombres))
        return filas


class IdentidadFalsa:
    def __init__(self) -> None:
        self.cuentas: dict[uuid.UUID, ResumenCuenta] = {}
        self.restablecidas: list[uuid.UUID] = []

    def agregar(self, documento, rol, estado="activa", ultimo_acceso=None) -> uuid.UUID:
        usuario_id = uuid.uuid4()
        self.cuentas[usuario_id] = ResumenCuenta(usuario_id, documento, rol, estado, ultimo_acceso)
        return usuario_id

    def crear_cuenta(self, documento, rol):
        return self.agregar(documento, rol, estado="pendiente"), "K7M2QX"

    def actualizar_cuenta(self, usuario_id, *, documento, rol):
        actual = self.cuentas[usuario_id]
        self.cuentas[usuario_id] = ResumenCuenta(usuario_id, documento, rol, actual.estado, actual.ultimo_acceso)

    def restablecer_cuenta(self, usuario_id):
        self.restablecidas.append(usuario_id)
        actual = self.cuentas[usuario_id]
        self.cuentas[usuario_id] = ResumenCuenta(
            usuario_id, actual.documento, actual.rol, "pendiente", actual.ultimo_acceso
        )
        return "Q9W8E7"

    def cambiar_estado_cuenta(self, usuario_id, estado):
        actual = self.cuentas[usuario_id]
        self.cuentas[usuario_id] = ResumenCuenta(usuario_id, actual.documento, actual.rol, estado, actual.ultimo_acceso)
        return estado

    def resumen_cuentas(self, usuario_ids):
        return {i: self.cuentas[i] for i in usuario_ids if i in self.cuentas}

    def documento_registrado(self, documento):
        return any(c.documento == documento for c in self.cuentas.values())


class AuditorFalso:
    def __init__(self) -> None:
        self.eventos: list[dict] = []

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
    ) -> None:
        self.eventos.append(
            {
                "tipo": tipo,
                "entidad": entidad,
                "antes": antes,
                "despues": despues,
                "usuario": usuario,
                "rol": rol,
                "ip": ip,
                "usuario_id": usuario_id,
                "entidad_id": entidad_id,
            }
        )


@pytest.fixture
def entorno():
    repositorio, identidad, auditor = RepositorioFalso(), IdentidadFalsa(), AuditorFalso()
    servicio = ServicioPersonas(
        repositorio,
        identidad,
        auditoria=auditor,
        sesion=object(),  # type: ignore[arg-type]
        reloj=lambda: AHORA,
    )
    return servicio, repositorio, identidad, auditor


def _cuenta(repositorio, identidad, *, rol, documento, nombres="Ana", apellidos="Torres Lapa", estado="activa"):
    usuario_id = identidad.agregar(documento, rol, estado=estado)
    return repositorio.crear_persona(usuario_id, documento, nombres, apellidos), usuario_id


def _actor(repositorio, identidad, rol="administrador", documento="10456723", nombres="Marco", apellidos="Ayala Sulca"):
    _, usuario_id = _cuenta(repositorio, identidad, rol=rol, documento=documento, nombres=nombres, apellidos=apellidos)
    return UsuarioAutenticado(
        id=usuario_id, rol=rol, documento=documento, version_sesion=0, inicio_sesion=AHORA, csrf="x"
    )


# --- Listado ------------------------------------------------------------------------------------


def test_listar_con_contadores_filtros_y_presentacion(entorno):
    servicio, repositorio, identidad, _ = entorno
    actor = _actor(repositorio, identidad)
    apoderado, _ = _cuenta(repositorio, identidad, rol="apoderado", documento="40871256", estado="bloqueada")
    repositorio.menores[apoderado.id] = 2
    _cuenta(repositorio, identidad, rol="docente", documento="45876102", estado="pendiente")

    todas = servicio.listar(actor, estado="todas", rol="Todos", q="")
    filtrada = servicio.listar(actor, estado="todas", rol="Todos", q="40871256")

    assert (todas.total, todas.activas, todas.pendientes, todas.bloqueadas) == (3, 1, 1, 1)
    assert len(filtrada.cuentas) == 1
    cuenta = filtrada.cuentas[0]
    assert (cuenta.rol, cuenta.estado, cuenta.extra, cuenta.ultimo_acceso) == (
        "Apoderado",
        "bloqueada",
        " · 2 menores",
        "—",
    )
    assert cuenta.codigo_activacion is None
    assert [c.rol for c in servicio.listar(actor, estado="pendiente", rol="Docente", q="").cuentas] == ["Docente"]


def test_roles_no_autorizados_no_listan(entorno):
    servicio, repositorio, identidad, _ = entorno
    actor = _actor(repositorio, identidad, rol="docente", documento="41257836")

    with pytest.raises(PermisoCuentaDenegadoError):
        servicio.listar(actor, estado="todas", rol="Todos", q="")


# --- Alta y edición -----------------------------------------------------------------------------


def test_crear_cuenta_de_personal_registra_auditoria_con_el_actor(entorno):
    servicio, repositorio, identidad, auditor = entorno
    actor = _actor(
        repositorio,
        identidad,
        rol="secretariaAcademica",
        documento="40128833",
        nombres="Patricia",
        apellidos="Vílchez Sulca",
    )

    resultado = servicio.crear(actor, nombre="Pedro Quispe Lapa", dni="48123456", rol="Docente", ip=IP)

    assert resultado.codigo_activacion == "K7M2QX"
    assert resultado.cuenta.estado == "pendiente"
    persona = repositorio.obtener(uuid.UUID(resultado.cuenta.id))
    assert (persona.nombres, persona.apellidos) == ("Pedro", "Quispe Lapa")
    assert repositorio.personal[persona.id] == ("docente", True)
    assert auditor.eventos[-1] == {
        "tipo": "Cuenta",
        "entidad": "Cuenta de Pedro Quispe Lapa (Docente)",
        "antes": "—",
        "despues": "Creada",
        "usuario": "Patricia Vílchez Sulca",
        "rol": "Secretaría Académica",
        "ip": IP,
        "usuario_id": actor.id,
        "entidad_id": persona.id,
    }


def test_crear_apoderado_no_crea_fila_de_personal(entorno):
    servicio, repositorio, identidad, _ = entorno
    actor = _actor(repositorio, identidad)

    resultado = servicio.crear(actor, nombre="Pedro Quispe Lapa", dni="48123456", rol="Apoderado", ip=IP)

    assert uuid.UUID(resultado.cuenta.id) not in repositorio.personal


def test_crear_rechaza_dni_duplicado_y_datos_invalidos(entorno):
    servicio, repositorio, identidad, auditor = entorno
    actor = _actor(repositorio, identidad)

    with pytest.raises(CuentaDuplicadaError):
        servicio.crear(actor, nombre="Otro Nombre", dni="10456723", rol="Docente", ip=IP)
    with pytest.raises(DatosCuentaInvalidosError):
        servicio.crear(actor, nombre="Pedro", dni="48123456", rol="Docente", ip=IP)
    with pytest.raises(DatosCuentaInvalidosError):
        servicio.crear(actor, nombre="Otro Admin", dni="48123456", rol="Administrador", ip=IP)
    assert auditor.eventos == []


def test_secretaria_no_crea_ni_asciende_a_direccion(entorno):
    servicio, repositorio, identidad, auditor = entorno
    actor = _actor(repositorio, identidad, rol="secretariaAcademica", documento="40128833")
    docente, _ = _cuenta(repositorio, identidad, rol="docente", documento="41257836")
    direccion, _ = _cuenta(repositorio, identidad, rol="direccion", documento="09871245")

    with pytest.raises(PermisoCuentaDenegadoError):
        servicio.crear(actor, nombre="Gloria Mendoza Yupanqui", dni="48123456", rol="Dirección", ip=IP)
    with pytest.raises(PermisoCuentaDenegadoError):
        servicio.editar(actor, docente.id, nombre="Ana Torres Lapa", dni="41257836", rol="Dirección", ip=IP)
    with pytest.raises(PermisoCuentaDenegadoError):
        servicio.editar(actor, direccion.id, nombre="Ana Torres Lapa", dni="09871245", rol="Dirección", ip=IP)
    assert auditor.eventos == []


def test_editar_registra_un_evento_por_campo_cambiado_y_ajusta_personal(entorno):
    servicio, repositorio, identidad, auditor = entorno
    actor = _actor(repositorio, identidad)
    persona, usuario_id = _cuenta(
        repositorio, identidad, rol="docente", documento="41257836", nombres="Julio", apellidos="Gamboa Rojas"
    )
    repositorio.asegurar_personal(persona.id, "docente")

    cuenta = servicio.editar(actor, persona.id, nombre="Julio Gamboa Rojas", dni="41257837", rol="Apoderado", ip=IP)

    assert (cuenta.dni, cuenta.rol) == ("41257837", "Apoderado")
    assert identidad.cuentas[usuario_id].documento == "41257837"
    assert repositorio.personal[persona.id] == ("docente", False)
    assert [e["entidad"] for e in auditor.eventos] == [
        "Cuenta de Julio Gamboa Rojas · DNI",
        "Cuenta de Julio Gamboa Rojas · Rol",
    ]
    assert auditor.eventos[-1]["antes"] == "Docente" and auditor.eventos[-1]["despues"] == "Apoderado"
    assert all(e["usuario_id"] == actor.id and e["ip"] == IP for e in auditor.eventos)


def test_cuenta_administrador_esta_protegida_y_cuenta_inexistente_responde_404(entorno):
    servicio, repositorio, identidad, _ = entorno
    actor = _actor(repositorio, identidad)
    otro_admin, _ = _cuenta(repositorio, identidad, rol="administrador", documento="10456724")

    with pytest.raises(OperacionCuentaProtegidaError):
        servicio.cambiar_estado(actor, otro_admin.id, "bloqueada", ip=IP)
    with pytest.raises(CuentaPersonaNoEncontradaError):
        servicio.cambiar_estado(actor, uuid.uuid4(), "bloqueada", ip=IP)


# --- Restablecimiento y bloqueo -----------------------------------------------------------------


def test_solo_el_administrador_restablece(entorno):
    servicio, repositorio, identidad, auditor = entorno
    direccion = _actor(repositorio, identidad, rol="direccion", documento="09871245")
    persona, usuario_id = _cuenta(
        repositorio, identidad, rol="apoderado", documento="40871256", nombres="Rosa", apellidos="Huamán Ccori"
    )

    with pytest.raises(PermisoCuentaDenegadoError):
        servicio.restablecer(direccion, persona.id, ip=IP)

    administrador = _actor(repositorio, identidad, documento="10456723")
    resultado = servicio.restablecer(administrador, persona.id, ip=IP)

    assert resultado.codigo_activacion == "Q9W8E7"
    assert identidad.restablecidas == [usuario_id]
    assert auditor.eventos[-1]["antes"] == "Activa"
    assert auditor.eventos[-1]["despues"] == "Contraseña restablecida"
    assert auditor.eventos[-1]["usuario_id"] == administrador.id
    assert auditor.eventos[-1]["ip"] == IP


def test_bloquear_y_desbloquear_con_auditoria(entorno):
    servicio, repositorio, identidad, auditor = entorno
    actor = _actor(repositorio, identidad, rol="direccion", documento="09871245")
    persona, _ = _cuenta(
        repositorio, identidad, rol="apoderado", documento="40871256", nombres="Rosa", apellidos="Huamán Ccori"
    )

    assert servicio.cambiar_estado(actor, persona.id, "bloqueada", ip=IP).estado == "bloqueada"
    assert servicio.cambiar_estado(actor, persona.id, "activa", ip=IP).estado == "activa"
    assert [(e["antes"], e["despues"]) for e in auditor.eventos] == [("Activa", "Bloqueada"), ("Bloqueada", "Activa")]
    assert auditor.eventos[0]["entidad"] == "Cuenta de Rosa Huamán Ccori"
    assert all(e["usuario_id"] == actor.id and e["ip"] == IP for e in auditor.eventos)


def test_listar_incluye_grado_seccion_en_extra_de_estudiantes_via_contexto_escolar(entorno):
    servicio, repositorio, identidad, _ = entorno
    actor = _actor(repositorio, identidad)
    persona_con_aula, _ = _cuenta(
        repositorio, identidad, rol="estudiante", documento="72458193", nombres="Luis", apellidos="Quispe Huamán"
    )
    persona_en_pool, _ = _cuenta(
        repositorio, identidad, rol="estudiante", documento="78120046", nombres="Sofía", apellidos="Quispe Huamán"
    )
    est_con_aula = repositorio.registrar_estudiante(persona_con_aula.id, "05123472458193")
    est_en_pool = repositorio.registrar_estudiante(persona_en_pool.id, "05123478120046")

    class _ContextoFalso:
        def contexto_estudiantes(self, sesion, estudiante_ids):
            assert sesion is not None
            assert set(estudiante_ids) == {est_con_aula.id, est_en_pool.id}
            return {
                est_con_aula.id: ContextoEstudiante(grado_seccion="3.° B", tutor="Prof. Julio Gamboa"),
                est_en_pool.id: ContextoEstudiante(grado_seccion="", tutor=""),
            }

        def secciones_de_docente(self, sesion, personal_id):
            return []

    registrar_contexto_escolar(_ContextoFalso())
    try:
        resultado = servicio.listar(actor, estado="todas", rol="Estudiante", q="")
    finally:
        registrar_contexto_escolar(None)

    extras = {c.dni: c.extra for c in resultado.cuentas}
    assert extras == {"72458193": " · 3.° B", "78120046": ""}


def test_datos_estudiantes_devuelve_ficha_y_apoderado_principal(entorno):
    servicio, repositorio, identidad, _ = entorno
    p1, _ = _cuenta(
        repositorio, identidad, rol="estudiante", documento="72458193", nombres="Luis Ángel", apellidos="Quispe Huamán"
    )
    p2, _ = _cuenta(
        repositorio, identidad, rol="estudiante", documento="78120046", nombres="Sofía", apellidos="Quispe Huamán"
    )
    est1 = repositorio.registrar_estudiante(p1.id, "05123472458193", apoderado="Rosa Huamán Ccori")
    est2 = repositorio.registrar_estudiante(p2.id, "05123478120046")

    assert servicio.datos_estudiantes([]) == {}
    datos = servicio.datos_estudiantes([est1.id, est2.id])
    assert datos[est1.id] == InfoEstudiante(
        estudiante_id=est1.id,
        persona_id=p1.id,
        nombre_completo="Luis Ángel Quispe Huamán",
        documento="72458193",
        codigo_siagie="05123472458193",
        apoderado_principal="Rosa Huamán Ccori",
    )
    assert datos[est2.id].apoderado_principal == "Sin apoderado vinculado"


# --- Ficha de estudiante y listado básico (tareas 2.1 - 2.2) ------------------------------------


def test_asegurar_ficha_estudiante_crea_reutiliza_y_rechaza_conflictos(entorno):
    servicio, repositorio, identidad, _ = entorno
    ana, _ = _cuenta(
        repositorio, identidad, rol="estudiante", documento="72458191", nombres="Ana", apellidos="Alumna Uno"
    )
    otra, _ = _cuenta(
        repositorio, identidad, rol="estudiante", documento="72458192", nombres="Berta", apellidos="Alumna Dos"
    )
    apoderado, _ = _cuenta(
        repositorio, identidad, rol="apoderado", documento="40871256", nombres="Pedro", apellidos="Apoderado Uno"
    )

    creada = servicio.asegurar_ficha_estudiante(ana.id, "05123487210301")
    assert creada.persona_id == ana.id
    assert creada.codigo_siagie == "05123487210301"

    # Reutiliza la misma ficha con el mismo código
    reutilizada = servicio.asegurar_ficha_estudiante(ana.id, "05123487210301")
    assert reutilizada.estudiante_id == creada.estudiante_id

    # Código distinto para la misma ficha -> 409
    with pytest.raises(FichaEstudianteConflictoError):
        servicio.asegurar_ficha_estudiante(ana.id, "05123487210999")

    # Código ya ocupado por otra persona -> 409
    with pytest.raises(FichaEstudianteConflictoError):
        servicio.asegurar_ficha_estudiante(otra.id, "05123487210301")

    # Cuenta de otro rol -> 422
    with pytest.raises(DatosCuentaInvalidosError):
        servicio.asegurar_ficha_estudiante(apoderado.id, "05123487210302")


def test_listar_estudiantes_basicos_incluye_con_y_sin_ficha(entorno):
    servicio, repositorio, identidad, _ = entorno
    ana, _ = _cuenta(
        repositorio, identidad, rol="estudiante", documento="72458191", nombres="Ana", apellidos="Alumna Uno"
    )
    carlos, _ = _cuenta(
        repositorio, identidad, rol="estudiante", documento="72458192", nombres="Carlos", apellidos="Zapata Ruiz"
    )
    _cuenta(repositorio, identidad, rol="docente", documento="41257836", nombres="Julio", apellidos="Gamboa Rojas")
    ficha_carlos = repositorio.registrar_estudiante(carlos.id, "05123487210201")

    basicos = servicio.listar_estudiantes_basicos()
    assert basicos == [
        EstudianteBasico(
            persona_id=ana.id,
            nombre_completo="Ana Alumna Uno",
            documento="72458191",
            estudiante_id=None,
            codigo_siagie=None,
        ),
        EstudianteBasico(
            persona_id=carlos.id,
            nombre_completo="Carlos Zapata Ruiz",
            documento="72458192",
            estudiante_id=ficha_carlos.id,
            codigo_siagie="05123487210201",
        ),
    ]


# --- Vínculos apoderado-estudiante (tareas 2.3 - 2.4) -------------------------------------------


def test_vincular_desvincular_y_cambiar_principal_con_auditoria(entorno):
    servicio, repositorio, identidad, auditor = entorno
    admin = _actor(repositorio, identidad, rol="administrador", documento="10456723")
    pedro, _ = _cuenta(
        repositorio, identidad, rol="apoderado", documento="40871256", nombres="Pedro", apellidos="Apoderado Uno"
    )
    rosa, _ = _cuenta(
        repositorio, identidad, rol="apoderado", documento="40871257", nombres="Rosa", apellidos="Madre Dos"
    )
    ana, _ = _cuenta(
        repositorio, identidad, rol="estudiante", documento="72458191", nombres="Ana", apellidos="Alumna Uno"
    )
    repositorio.registrar_estudiante(ana.id, "05123487210301")

    # Alta principal
    salida = servicio.vincular(
        admin, pedro.id, estudiante_persona_id=ana.id, parentesco="Padre", es_principal=True, ip=IP
    )
    assert len(salida.vinculos) == 1
    assert salida.vinculos[0].parentesco == "Padre"
    assert salida.vinculos[0].es_principal is True
    assert auditor.eventos[-1] == {
        "tipo": "Cuenta",
        "entidad": "Vínculo Pedro Apoderado Uno – Ana Alumna Uno",
        "antes": "—",
        "despues": "Vinculado (Padre, principal)",
        "usuario": "Marco Ayala Sulca",
        "rol": "Administrador",
        "ip": IP,
        "usuario_id": admin.id,
        "entidad_id": pedro.id,
    }

    # Segundo apoderado marcado como principal desmarca al primero sin eliminarlo
    servicio.vincular(
        admin, rosa.id, estudiante_persona_id=ana.id, parentesco="Madre", es_principal=True, ip=IP
    )
    vinculos_pedro = servicio.listar_vinculos(admin, pedro.id)
    vinculos_rosa = servicio.listar_vinculos(admin, rosa.id)
    assert len(vinculos_pedro.vinculos) == 1 and vinculos_pedro.vinculos[0].es_principal is False
    assert len(vinculos_rosa.vinculos) == 1 and vinculos_rosa.vinculos[0].es_principal is True

    # Baja con auditoría
    tras_baja = servicio.desvincular(admin, pedro.id, ana.id, ip=IP)
    assert tras_baja.vinculos == []
    assert auditor.eventos[-1]["entidad"] == "Vínculo Pedro Apoderado Uno – Ana Alumna Uno"
    assert auditor.eventos[-1]["antes"] == "Vinculado"
    assert auditor.eventos[-1]["despues"] == "Desvinculado"


def test_vincular_rechaza_duplicado_sin_ficha_rol_incorrecto_y_permisos(entorno):
    servicio, repositorio, identidad, auditor = entorno
    admin = _actor(repositorio, identidad, rol="administrador", documento="10456723")
    direccion = _actor(repositorio, identidad, rol="direccion", documento="09871245")
    secretaria = _actor(repositorio, identidad, rol="secretariaAcademica", documento="40128833")
    docente = _actor(repositorio, identidad, rol="docente", documento="41257836")
    pedro, _ = _cuenta(
        repositorio, identidad, rol="apoderado", documento="40871256", nombres="Pedro", apellidos="Apoderado Uno"
    )
    ana_sin_ficha, _ = _cuenta(
        repositorio, identidad, rol="estudiante", documento="72458191", nombres="Ana", apellidos="Sin Ficha"
    )
    luis_con_ficha, _ = _cuenta(
        repositorio, identidad, rol="estudiante", documento="72458192", nombres="Luis", apellidos="Con Ficha"
    )
    repositorio.registrar_estudiante(luis_con_ficha.id, "05123487210301")

    # Sin ficha -> 409
    with pytest.raises(VinculoConflictoError, match="matrícula"):
        servicio.vincular(
            admin, pedro.id, estudiante_persona_id=ana_sin_ficha.id, parentesco="Padre", es_principal=True, ip=IP
        )

    # Cuenta que no es Apoderado -> 422
    with pytest.raises(DatosVinculoInvalidosError):
        servicio.vincular(
            admin,
            luis_con_ficha.id,
            estudiante_persona_id=luis_con_ficha.id,
            parentesco="Otro",
            es_principal=False,
            ip=IP,
        )

    # Dirección y Secretaría sí pueden listar/vincular
    servicio.vincular(
        secretaria, pedro.id, estudiante_persona_id=luis_con_ficha.id, parentesco="Padre", es_principal=False, ip=IP
    )
    assert len(servicio.listar_vinculos(direccion, pedro.id).vinculos) == 1

    # Duplicado -> 409
    with pytest.raises(VinculoConflictoError):
        servicio.vincular(
            admin, pedro.id, estudiante_persona_id=luis_con_ficha.id, parentesco="Padre", es_principal=False, ip=IP
        )

    # Roles no autorizados -> 403
    for rol_no in ("docente", "auxiliar", "apoderado", "estudiante"):
        usuario_no = _actor(repositorio, identidad, rol=rol_no, documento=f"9900000{len(rol_no)}")
        with pytest.raises(PermisoCuentaDenegadoError):
            servicio.listar_vinculos(usuario_no, pedro.id)
        with pytest.raises(PermisoCuentaDenegadoError):
            servicio.vincular(
                usuario_no,
                pedro.id,
                estudiante_persona_id=luis_con_ficha.id,
                parentesco="Padre",
                es_principal=False,
                ip=IP,
            )
        with pytest.raises(PermisoCuentaDenegadoError):
            servicio.desvincular(usuario_no, pedro.id, luis_con_ficha.id, ip=IP)
    assert len(auditor.eventos) == 1  # solo el alta exitosa de secretaría
    assert docente is not None


# --- Directorio de personal activo con estado de cuenta y documento -----------------------------


def test_directorio_listar_personal_activo_incluye_estado_cuenta_y_documento_sin_n_mas_1(monkeypatch):
    from types import SimpleNamespace

    from app.modules.personas.service import DirectorioPersonasBD

    u_act = uuid.uuid4()
    u_pen = uuid.uuid4()
    u_blq = uuid.uuid4()
    filas = [
        (
            SimpleNamespace(id=uuid.uuid4(), cargo="docente"),
            SimpleNamespace(
                id=uuid.uuid4(), usuarioId=u_act, documento="41257836", nombres="Julio", apellidos="Gamboa"
            ),
        ),
        (
            SimpleNamespace(id=uuid.uuid4(), cargo="docente"),
            SimpleNamespace(
                id=uuid.uuid4(), usuarioId=u_pen, documento="45876102", nombres="Lucía", apellidos="Tineo"
            ),
        ),
        (
            SimpleNamespace(id=uuid.uuid4(), cargo="auxiliar"),
            SimpleNamespace(
                id=uuid.uuid4(), usuarioId=u_blq, documento="40112233", nombres="Héctor", apellidos="Palomino"
            ),
        ),
    ]

    class _RepoStub:
        def __init__(self, _sesion):
            pass

        def listar_personal_activo(self, cargos=None):
            return filas

    llamadas_resumen: list[list[uuid.UUID]] = []

    class _IdentidadStub:
        def resumen_cuentas(self, usuario_ids):
            llamadas_resumen.append(list(usuario_ids))
            return {
                u_act: ResumenCuenta(u_act, "41257836", "docente", "activa", None),
                u_pen: ResumenCuenta(u_pen, "45876102", "docente", "pendiente", None),
                u_blq: ResumenCuenta(u_blq, "40112233", "auxiliar", "bloqueada", None),
            }

    monkeypatch.setattr("app.modules.personas.repository.RepositorioPersonasBD", _RepoStub)

    directorio = DirectorioPersonasBD(proveedor_identidad=lambda _s: _IdentidadStub())  # type: ignore[arg-type]
    personal = directorio.listar_personal_activo(object())  # type: ignore[arg-type]

    assert len(llamadas_resumen) == 1
    assert [(p.nombre_completo, p.cargo, p.documento, p.estado_cuenta) for p in personal] == [
        ("Julio Gamboa", "docente", "41257836", "activa"),
        ("Lucía Tineo", "docente", "45876102", "pendiente"),
        ("Héctor Palomino", "auxiliar", "40112233", "bloqueada"),
    ]
