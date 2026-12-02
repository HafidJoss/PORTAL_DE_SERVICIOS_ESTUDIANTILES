# Spec: identidad · Requirement: Autenticación en servidor con contraseña verificada y sesión en cookie segura (RF14, AC04)  # noqa: E501
# Spec: identidad · Requirement: Renovación, vencimiento e invalidación de la sesión (RF14, ADR-004)
"""Pruebas unitarias del service de identidad con repository y directorio falsos (sin BD)."""

import logging
import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta

import pytest

from app.core.config import Configuracion
from app.core.directorio import HijoPerfil, PerfilPersona
from app.core.ocupacion import ContextoEstudiante
from app.core.seguridad import hashear_contrasena, verificar_contrasena
from app.modules.identidad.exceptions import (
    CodigoActivacionInvalidoError,
    ContrasenaInvalidaError,
    CredencialesInvalidasError,
    CsrfInvalidoError,
    CuentaBloqueadaError,
    CuentaBloqueadaTemporalmenteError,
    SesionInvalidaError,
)
from app.modules.identidad.service import ServicioIdentidad

AHORA = datetime(2026, 11, 20, 9, 0, tzinfo=UTC)
CLAVE = "Portal2026!"


@dataclass
class UsuarioFalso:
    documento: str
    rol: str
    estado: str = "activa"
    hashContrasena: str | None = None
    versionSesion: int = 0
    intentosFallidos: int = 0
    bloqueadoHasta: datetime | None = None
    ultimoAcceso: datetime | None = None
    avisoAceptadoId: uuid.UUID | None = None
    avisoAceptadoEn: datetime | None = None
    id: uuid.UUID = field(default_factory=uuid.uuid4)


@dataclass
class CodigoFalso:
    usuarioId: uuid.UUID
    codigoHash: str
    expiraEn: datetime
    usadoEn: datetime | None = None
    id: uuid.UUID = field(default_factory=uuid.uuid4)


@dataclass
class AvisoFalso:
    numeroVersion: str = "2026.1"
    contenido: str = "Ley N.º 29733"
    vigenteDesde: date = date(2026, 3, 1)
    id: uuid.UUID = field(default_factory=uuid.uuid4)


class RepositorioFalso:
    def __init__(self) -> None:
        self.usuarios: dict[uuid.UUID, UsuarioFalso] = {}
        self.codigos: list[CodigoFalso] = []
        self.aviso: AvisoFalso | None = AvisoFalso()

    def agregar(self, **datos) -> UsuarioFalso:
        usuario = UsuarioFalso(**datos)
        self.usuarios[usuario.id] = usuario
        return usuario

    def buscar_por_documento(self, documento):
        return next((u for u in self.usuarios.values() if u.documento == documento), None)

    def obtener(self, usuario_id):
        return self.usuarios.get(usuario_id)

    def obtener_varios(self, ids):
        return [self.usuarios[i] for i in ids if i in self.usuarios]

    def incrementar_intentos(self, usuario_id):
        self.usuarios[usuario_id].intentosFallidos += 1
        return self.usuarios[usuario_id].intentosFallidos

    def bloquear_temporalmente(self, usuario_id, hasta):
        self.usuarios[usuario_id].intentosFallidos = 0
        self.usuarios[usuario_id].bloqueadoHasta = hasta

    def registrar_ingreso(self, usuario_id, ahora):
        usuario = self.usuarios[usuario_id]
        usuario.intentosFallidos, usuario.bloqueadoHasta, usuario.ultimoAcceso = 0, None, ahora

    def incrementar_version_sesion(self, usuario_id):
        self.usuarios[usuario_id].versionSesion += 1
        return self.usuarios[usuario_id].versionSesion

    def guardar_contrasena(self, usuario_id, hash_contrasena):
        self.usuarios[usuario_id].hashContrasena = hash_contrasena

    def crear_usuario(self, documento, rol):
        return self.agregar(documento=documento, rol=rol, estado="pendiente")

    def actualizar_datos(self, usuario_id, *, documento, rol):
        self.usuarios[usuario_id].documento, self.usuarios[usuario_id].rol = documento, rol

    def cambiar_estado(self, usuario_id, estado):
        self.usuarios[usuario_id].estado = estado

    def ultimo_codigo_sin_usar(self, usuario_id):
        sin_usar = [c for c in self.codigos if c.usuarioId == usuario_id and c.usadoEn is None]
        return sin_usar[-1] if sin_usar else None

    def crear_codigo(self, usuario_id, codigo_hash, expira_en):
        self.codigos.append(CodigoFalso(usuarioId=usuario_id, codigoHash=codigo_hash, expiraEn=expira_en))

    def invalidar_codigos(self, usuario_id, ahora):
        for codigo in self.codigos:
            if codigo.usuarioId == usuario_id and codigo.usadoEn is None and codigo.expiraEn > ahora:
                codigo.expiraEn = ahora

    def marcar_codigo_usado(self, codigo_id, ahora):
        next(c for c in self.codigos if c.id == codigo_id).usadoEn = ahora

    def aviso_vigente(self, hoy):
        return self.aviso

    def registrar_aceptacion_aviso(self, usuario_id, aviso_id, ahora):
        self.usuarios[usuario_id].avisoAceptadoId, self.usuarios[usuario_id].avisoAceptadoEn = aviso_id, ahora


class DirectorioFalso:
    def __init__(self) -> None:
        self.perfiles: dict[uuid.UUID, PerfilPersona] = {}

    def perfil_de_usuario(self, sesion, usuario_id):
        return self.perfiles.get(usuario_id)

    def estudiantes_de_apoderado(self, sesion, apoderado_id):
        return set()


class ContextoEscolarFalso:
    def __init__(self) -> None:
        self.estudiantes: dict[uuid.UUID, ContextoEstudiante] = {}
        self.docentes: dict[uuid.UUID, list[str]] = {}
        self.llamadas_contexto: list[list[uuid.UUID]] = []

    def contexto_estudiantes(self, sesion, estudiante_ids):
        self.llamadas_contexto.append(list(estudiante_ids))
        return {eid: self.estudiantes[eid] for eid in estudiante_ids if eid in self.estudiantes}

    def secciones_de_docente(self, sesion, personal_id):
        return list(self.docentes.get(personal_id, []))


class Reloj:
    def __init__(self, ahora: datetime) -> None:
        self.ahora = ahora

    def __call__(self) -> datetime:
        return self.ahora


@pytest.fixture
def repositorio() -> RepositorioFalso:
    return RepositorioFalso()


@pytest.fixture
def directorio() -> DirectorioFalso:
    return DirectorioFalso()


@pytest.fixture
def contexto_escolar() -> ContextoEscolarFalso:
    return ContextoEscolarFalso()


@pytest.fixture
def reloj() -> Reloj:
    return Reloj(AHORA)


@pytest.fixture
def servicio(repositorio, directorio, reloj) -> ServicioIdentidad:
    configuracion = Configuracion(secreto_jwt="secreto-de-pruebas-con-longitud-suficiente-1234")
    return ServicioIdentidad(repositorio, sesion=None, directorio=directorio, configuracion=configuracion, reloj=reloj)


@pytest.fixture
def servicio_con_contexto(repositorio, directorio, contexto_escolar, reloj) -> ServicioIdentidad:
    configuracion = Configuracion(secreto_jwt="secreto-de-pruebas-con-longitud-suficiente-1234")
    return ServicioIdentidad(
        repositorio,
        sesion=None,
        directorio=directorio,
        contexto_escolar=contexto_escolar,
        configuracion=configuracion,
        reloj=reloj,
    )


def _activo(
    repositorio: RepositorioFalso, rol: str = "estudiante", documento: str = "72458193", **datos
) -> UsuarioFalso:
    return repositorio.agregar(documento=documento, rol=rol, hashContrasena=hashear_contrasena(CLAVE), **datos)


# --- Ingreso ------------------------------------------------------------------------------------


def test_ingreso_correcto_emite_token_reinicia_intentos_y_actualiza_ultimo_acceso(servicio, repositorio):
    usuario = _activo(repositorio, intentosFallidos=3)

    emitida = servicio.iniciar_sesion("72458193", CLAVE, ip="181.65.22.14")

    assert emitida.token and emitida.csrf
    assert emitida.expira == AHORA + timedelta(minutes=30)
    assert usuario.intentosFallidos == 0
    assert usuario.ultimoAcceso == AHORA


def test_contrasena_incorrecta_incrementa_intentos(servicio, repositorio):
    usuario = _activo(repositorio)

    with pytest.raises(CredencialesInvalidasError):
        servicio.iniciar_sesion("72458193", "incorrecta", ip="181.65.22.14")

    assert usuario.intentosFallidos == 1


def test_dni_inexistente_responde_igual_que_contrasena_incorrecta(servicio):
    with pytest.raises(CredencialesInvalidasError) as error:
        servicio.iniciar_sesion("99999999", CLAVE, ip="181.65.22.14")

    assert str(error.value) == str(CredencialesInvalidasError())


def test_quinto_fallo_bloquea_y_el_siguiente_ingreso_responde_429(servicio, repositorio):
    usuario = _activo(repositorio, intentosFallidos=4)

    with pytest.raises(CredencialesInvalidasError):
        servicio.iniciar_sesion("72458193", "incorrecta", ip="181.65.22.14")
    with pytest.raises(CuentaBloqueadaTemporalmenteError):
        servicio.iniciar_sesion("72458193", CLAVE, ip="181.65.22.14")

    assert usuario.bloqueadoHasta == AHORA + timedelta(minutes=15)


def test_cuenta_bloqueada_por_el_personal_responde_403(servicio, repositorio):
    _activo(repositorio, estado="bloqueada")

    with pytest.raises(CuentaBloqueadaError):
        servicio.iniciar_sesion("72458193", CLAVE, ip="181.65.22.14")


def test_ingreso_registra_eventos_en_el_log_de_accesos(servicio, repositorio, caplog):
    _activo(repositorio)

    with caplog.at_level(logging.INFO, logger="portal.accesos"):
        with pytest.raises(CredencialesInvalidasError):
            servicio.iniciar_sesion("72458193", "incorrecta", ip="181.65.22.14")
        servicio.iniciar_sesion("72458193", CLAVE, ip="181.65.22.14")

    mensajes = [registro.getMessage() for registro in caplog.records]
    assert any('"evento": "inicioFallido"' in m and "72****93" in m and "181.65.22.14" in m for m in mensajes)
    assert any('"evento": "inicioSesion"' in m for m in mensajes)


# --- Autenticación del token ---------------------------------------------------------------------


def test_autenticar_token_valido_devuelve_el_usuario_sin_renovar(servicio, repositorio, reloj):
    usuario = _activo(repositorio)
    emitida = servicio.iniciar_sesion("72458193", CLAVE, ip="181.65.22.14")
    reloj.ahora = AHORA + timedelta(minutes=5)

    autenticado, renovada = servicio.autenticar(emitida.token, metodo="GET", csrf_recibido=None)

    assert autenticado.id == usuario.id
    assert autenticado.rol == "estudiante"
    assert renovada is None


def test_autenticar_sin_token_o_con_token_vencido_es_sesion_invalida(servicio, repositorio, reloj):
    _activo(repositorio)
    emitida = servicio.iniciar_sesion("72458193", CLAVE, ip="181.65.22.14")

    with pytest.raises(SesionInvalidaError):
        servicio.autenticar(None, metodo="GET", csrf_recibido=None)
    reloj.ahora = AHORA + timedelta(minutes=31)
    with pytest.raises(SesionInvalidaError):
        servicio.autenticar(emitida.token, metodo="GET", csrf_recibido=None)


def test_autenticar_renueva_cerca_del_vencimiento(servicio, repositorio, reloj):
    _activo(repositorio)
    emitida = servicio.iniciar_sesion("72458193", CLAVE, ip="181.65.22.14")
    reloj.ahora = AHORA + timedelta(minutes=20)

    _, renovada = servicio.autenticar(emitida.token, metodo="GET", csrf_recibido=None)

    assert renovada is not None
    assert renovada.expira == AHORA + timedelta(minutes=50)
    assert renovada.csrf == emitida.csrf


def test_sesion_de_mas_de_8_horas_es_invalida(servicio, repositorio, reloj):
    _activo(repositorio)
    token = servicio.iniciar_sesion("72458193", CLAVE, ip="181.65.22.14").token
    for minutos in range(20, 8 * 60, 20):
        reloj.ahora = AHORA + timedelta(minutes=minutos)
        _, renovada = servicio.autenticar(token, metodo="GET", csrf_recibido=None)
        token = renovada.token if renovada else token

    reloj.ahora = AHORA + timedelta(hours=8)
    with pytest.raises(SesionInvalidaError):
        servicio.autenticar(token, metodo="GET", csrf_recibido=None)


def test_mutacion_exige_csrf_coincidente(servicio, repositorio):
    _activo(repositorio)
    emitida = servicio.iniciar_sesion("72458193", CLAVE, ip="181.65.22.14")

    with pytest.raises(CsrfInvalidoError):
        servicio.autenticar(emitida.token, metodo="POST", csrf_recibido=None)
    with pytest.raises(CsrfInvalidoError):
        servicio.autenticar(emitida.token, metodo="POST", csrf_recibido="otro")
    autenticado, _ = servicio.autenticar(emitida.token, metodo="POST", csrf_recibido=emitida.csrf)
    assert autenticado.documento == "72458193"


def test_cerrar_sesion_invalida_los_tokens_anteriores(servicio, repositorio):
    _activo(repositorio)
    primera = servicio.iniciar_sesion("72458193", CLAVE, ip="181.65.22.14")
    segunda = servicio.iniciar_sesion("72458193", CLAVE, ip="181.65.22.14")
    autenticado, _ = servicio.autenticar(primera.token, metodo="POST", csrf_recibido=primera.csrf)

    servicio.cerrar_sesion(autenticado, ip="181.65.22.14")

    with pytest.raises(SesionInvalidaError):
        servicio.autenticar(segunda.token, metodo="GET", csrf_recibido=None)


def test_cuenta_bloqueada_despues_de_ingresar_invalida_la_sesion(servicio, repositorio):
    usuario = _activo(repositorio)
    emitida = servicio.iniciar_sesion("72458193", CLAVE, ip="181.65.22.14")

    servicio.cambiar_estado_cuenta(usuario.id, "bloqueada")

    with pytest.raises(SesionInvalidaError):
        servicio.autenticar(emitida.token, metodo="GET", csrf_recibido=None)


# --- Cambio de contraseña y activación -----------------------------------------------------------


def test_cambiar_contrasena_exige_la_actual_y_mantiene_la_sesion_en_curso(servicio, repositorio):
    usuario = _activo(repositorio)
    otra = servicio.iniciar_sesion("72458193", CLAVE, ip="181.65.22.14")
    actual = servicio.iniciar_sesion("72458193", CLAVE, ip="181.65.22.14")
    autenticado, _ = servicio.autenticar(actual.token, metodo="POST", csrf_recibido=actual.csrf)

    with pytest.raises(ContrasenaInvalidaError):
        servicio.cambiar_contrasena(autenticado, "incorrecta", "NuevaClave2026", ip="181.65.22.14")
    nueva_sesion = servicio.cambiar_contrasena(autenticado, CLAVE, "NuevaClave2026", ip="181.65.22.14")

    assert verificar_contrasena(usuario.hashContrasena, "NuevaClave2026")
    servicio.autenticar(nueva_sesion.token, metodo="GET", csrf_recibido=None)
    with pytest.raises(SesionInvalidaError):
        servicio.autenticar(otra.token, metodo="GET", csrf_recibido=None)


def test_activar_cuenta_con_codigo_vigente(servicio, repositorio):
    usuario = repositorio.agregar(documento="45876102", rol="docente", estado="pendiente")
    repositorio.crear_codigo(usuario.id, hashear_contrasena("K7M2QX"), AHORA + timedelta(hours=72))

    servicio.activar_cuenta("45876102", "K7M2QX", "ClaveNueva2026", acepta_privacidad=True, ip="181.65.22.14")

    assert usuario.estado == "activa"
    assert usuario.avisoAceptadoId == repositorio.aviso.id
    assert repositorio.codigos[0].usadoEn == AHORA
    assert servicio.iniciar_sesion("45876102", "ClaveNueva2026", ip="181.65.22.14").token


@pytest.mark.parametrize("caso", ["incorrecto", "usado", "vencido", "sin_aviso"])
def test_activar_cuenta_rechaza_codigo_invalido_o_sin_aceptar_aviso(servicio, repositorio, caso):
    usuario = repositorio.agregar(documento="45876102", rol="docente", estado="pendiente")
    expira = AHORA - timedelta(seconds=1) if caso == "vencido" else AHORA + timedelta(hours=72)
    repositorio.crear_codigo(usuario.id, hashear_contrasena("K7M2QX"), expira)
    if caso == "usado":
        repositorio.codigos[0].usadoEn = AHORA - timedelta(hours=1)

    with pytest.raises(CodigoActivacionInvalidoError):
        servicio.activar_cuenta(
            "45876102",
            "ZZZZZZ" if caso == "incorrecto" else "K7M2QX",
            "ClaveNueva2026",
            acepta_privacidad=caso != "sin_aviso",
            ip="181.65.22.14",
        )
    assert usuario.estado == "pendiente"


# --- Perfil de sesión ----------------------------------------------------------------------------


def test_perfil_de_apoderado_incluye_hijos_vinculados(servicio, repositorio, directorio):
    usuario = _activo(repositorio, rol="apoderado", documento="40871256")
    persona_id, hijo_id = uuid.uuid4(), uuid.uuid4()
    directorio.perfiles[usuario.id] = PerfilPersona(
        persona_id=persona_id,
        nombres="Rosa",
        apellidos="Huamán Ccori",
        hijos=[
            HijoPerfil(estudiante_id=hijo_id, codigo="05123487210042", nombres="Luis Ángel", apellidos="Quispe Huamán")
        ],
    )

    perfil = servicio.obtener_perfil(usuario.id)

    assert perfil.rol == "Apoderado"
    assert perfil.apoderado_id == str(persona_id)
    assert perfil.hijos_vinculados[0].estudiante_id == str(hijo_id)
    assert perfil.hijos_vinculados[0].iniciales == "LQ"


def test_perfil_de_administrador_incluye_institucion_y_alcance(servicio, repositorio, directorio):
    usuario = _activo(repositorio, rol="administrador", documento="10456723")
    directorio.perfiles[usuario.id] = PerfilPersona(persona_id=uuid.uuid4(), nombres="Marco", apellidos="Ayala Sulca")

    perfil = servicio.obtener_perfil(usuario.id)

    assert perfil.rol == "Administrador"
    assert perfil.institucion == "G.U.E. Mariscal Cáceres"
    assert perfil.alcance == "Primaria y Secundaria"


def test_perfil_de_estudiante_incluye_grado_seccion_y_tutor_cuando_hay_contexto(
    servicio, servicio_con_contexto, repositorio, directorio, contexto_escolar
):
    usuario = _activo(repositorio, rol="estudiante", documento="72458193")
    est_id = uuid.uuid4()
    directorio.perfiles[usuario.id] = PerfilPersona(
        persona_id=uuid.uuid4(),
        nombres="Luis Ángel",
        apellidos="Quispe Huamán",
        estudiante_id=est_id,
        codigo_estudiante="05123487210042",
    )
    contexto_escolar.estudiantes[est_id] = ContextoEstudiante(grado_seccion="3.° B", tutor="Julio Gamboa Rojas")

    sin_ctx = servicio.obtener_perfil(usuario.id)
    con_ctx = servicio_con_contexto.obtener_perfil(usuario.id)

    assert sin_ctx.grado_seccion is None
    assert sin_ctx.tutor is None
    assert con_ctx.grado_seccion == "3.° B"
    assert con_ctx.tutor == "Julio Gamboa Rojas"


def test_perfil_de_apoderado_consulta_hijos_en_lote_y_tolera_hijo_sin_matricula(
    servicio_con_contexto, repositorio, directorio, contexto_escolar
):
    usuario = _activo(repositorio, rol="apoderado", documento="40871256")
    hijo1_id, hijo2_id = uuid.uuid4(), uuid.uuid4()
    directorio.perfiles[usuario.id] = PerfilPersona(
        persona_id=uuid.uuid4(),
        nombres="Rosa",
        apellidos="Huamán Ccori",
        hijos=[
            HijoPerfil(
                estudiante_id=hijo1_id, codigo="05123487210042", nombres="Luis Ángel", apellidos="Quispe Huamán"
            ),
            HijoPerfil(estudiante_id=hijo2_id, codigo="05123487210187", nombres="Sofía", apellidos="Quispe Huamán"),
        ],
    )
    contexto_escolar.estudiantes[hijo1_id] = ContextoEstudiante(grado_seccion="3.° B", tutor="Julio Gamboa Rojas")

    perfil = servicio_con_contexto.obtener_perfil(usuario.id)

    assert contexto_escolar.llamadas_contexto == [[hijo1_id, hijo2_id]]
    assert perfil.hijos_vinculados[0].grado_seccion == "3.° B"
    assert perfil.hijos_vinculados[0].tutor == "Julio Gamboa Rojas"
    assert perfil.hijos_vinculados[1].grado_seccion == ""
    assert perfil.hijos_vinculados[1].tutor == ""


def test_perfil_de_docente_incluye_secciones_a_cargo(servicio_con_contexto, repositorio, directorio, contexto_escolar):
    usuario = _activo(repositorio, rol="docente", documento="41257836")
    personal_id = uuid.uuid4()
    directorio.perfiles[usuario.id] = PerfilPersona(
        persona_id=uuid.uuid4(),
        nombres="Julio",
        apellidos="Gamboa Rojas",
        personal_id=personal_id,
    )
    contexto_escolar.docentes[personal_id] = ["3.° B", "1.° A"]

    perfil = servicio_con_contexto.obtener_perfil(usuario.id)

    assert perfil.docente_id == str(personal_id)
    assert perfil.secciones_a_cargo == ["3.° B", "1.° A"]


# --- Operaciones de cuentas para personas --------------------------------------------------------


def test_crear_cuenta_devuelve_codigo_de_6_caracteres_guardado_como_hash(servicio, repositorio):
    usuario_id, codigo = servicio.crear_cuenta("48123456", "apoderado")

    assert len(codigo) == 6
    assert repositorio.usuarios[usuario_id].estado == "pendiente"
    assert verificar_contrasena(repositorio.codigos[0].codigoHash, codigo)


def test_restablecer_cuenta_invalida_codigos_previos_y_sesiones(servicio, repositorio):
    usuario = _activo(repositorio)
    repositorio.crear_codigo(usuario.id, hashear_contrasena("AAAAAA"), AHORA + timedelta(hours=10))
    emitida = servicio.iniciar_sesion("72458193", CLAVE, ip="181.65.22.14")

    codigo = servicio.restablecer_cuenta(usuario.id)

    assert usuario.estado == "pendiente" and usuario.hashContrasena is None
    assert repositorio.codigos[0].expiraEn == AHORA
    assert verificar_contrasena(repositorio.codigos[-1].codigoHash, codigo)
    with pytest.raises(SesionInvalidaError):
        servicio.autenticar(emitida.token, metodo="GET", csrf_recibido=None)


def test_desbloquear_vuelve_a_activa_o_pendiente_segun_tenga_contrasena(servicio, repositorio):
    con_clave = _activo(repositorio, estado="bloqueada")
    sin_clave = repositorio.agregar(documento="48123456", rol="apoderado", estado="bloqueada")

    assert servicio.cambiar_estado_cuenta(con_clave.id, "activa") == "activa"
    assert servicio.cambiar_estado_cuenta(sin_clave.id, "activa") == "pendiente"
