"""Capa de negocio de identidad: ingreso, sesión, activación y cuentas (RF14, RF29, ADR-004).

No importa FastAPI ni hace commit: la transacción la confirma la petición (Unit of Work).
"""

import json
import logging
import uuid
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

from app.core.config import Configuracion, obtener_configuracion
from app.core.directorio import DirectorioPersonas, PerfilPersona
from app.core.ocupacion import ContextoEscolar, ContextoEstudiante
from app.core.roles import etiqueta_rol
from app.core.seguridad import (
    TokenInvalidoError,
    debe_renovarse,
    decodificar_token,
    emitir_token,
    generar_csrf,
    hashear_contrasena,
    verificar_contra_hash_ficticio,
    verificar_contrasena,
)

from . import reglas
from .exceptions import (
    AvisoNoDisponibleError,
    CodigoActivacionInvalidoError,
    ContrasenaInvalidaError,
    CredencialesInvalidasError,
    CsrfInvalidoError,
    CuentaBloqueadaTemporalmenteError,
    CuentaNoEncontradaError,
    IdentidadError,
    SesionInvalidaError,
)
from .schemas import AvisoPrivacidadOut, HijoVinculadoOut, UsuarioSesionOut

registro_accesos = logging.getLogger("portal.accesos")

METODOS_MUTADORES = frozenset({"POST", "PUT", "PATCH", "DELETE"})
ROLES_INSTITUCIONALES = frozenset({"administrador", "direccion", "secretariaAcademica"})


class RepositorioIdentidad(Protocol):
    def buscar_por_documento(self, documento: str) -> Any: ...
    def obtener(self, usuario_id: uuid.UUID) -> Any: ...
    def obtener_varios(self, ids: Iterable[uuid.UUID]) -> list[Any]: ...
    def incrementar_intentos(self, usuario_id: uuid.UUID) -> int: ...
    def bloquear_temporalmente(self, usuario_id: uuid.UUID, hasta: datetime) -> None: ...
    def registrar_ingreso(self, usuario_id: uuid.UUID, ahora: datetime) -> None: ...
    def incrementar_version_sesion(self, usuario_id: uuid.UUID) -> int: ...
    def guardar_contrasena(self, usuario_id: uuid.UUID, hash_contrasena: str | None) -> None: ...
    def crear_usuario(self, documento: str, rol: str) -> Any: ...
    def actualizar_datos(self, usuario_id: uuid.UUID, *, documento: str, rol: str) -> None: ...
    def cambiar_estado(self, usuario_id: uuid.UUID, estado: str) -> None: ...
    def ultimo_codigo_sin_usar(self, usuario_id: uuid.UUID) -> Any: ...
    def crear_codigo(self, usuario_id: uuid.UUID, codigo_hash: str, expira_en: datetime) -> None: ...
    def invalidar_codigos(self, usuario_id: uuid.UUID, ahora: datetime) -> None: ...
    def marcar_codigo_usado(self, codigo_id: uuid.UUID, ahora: datetime) -> None: ...
    def aviso_vigente(self, hoy) -> Any: ...
    def registrar_aceptacion_aviso(self, usuario_id: uuid.UUID, aviso_id: uuid.UUID, ahora: datetime) -> None: ...


@dataclass(frozen=True)
class UsuarioAutenticado:
    """Usuario de la petición en curso (lo consumen las dependencias de los demás módulos)."""

    id: uuid.UUID
    rol: str
    documento: str
    version_sesion: int
    inicio_sesion: datetime
    csrf: str

    @property
    def etiqueta_rol(self) -> str:
        return etiqueta_rol(self.rol)


@dataclass(frozen=True)
class SesionEmitida:
    token: str
    csrf: str
    expira: datetime
    usuario_id: uuid.UUID


@dataclass(frozen=True)
class ResumenCuenta:
    usuario_id: uuid.UUID
    documento: str
    rol: str
    estado: str
    ultimo_acceso: datetime | None


class ServicioIdentidad:
    def __init__(
        self,
        repositorio: RepositorioIdentidad,
        *,
        sesion: Any = None,
        directorio: DirectorioPersonas | None = None,
        contexto_escolar: ContextoEscolar | None = None,
        configuracion: Configuracion | None = None,
        reloj: Callable[[], datetime] | None = None,
    ) -> None:
        self._repo = repositorio
        self._sesion = sesion
        self._directorio = directorio
        self._contexto_escolar = contexto_escolar
        self._config = configuracion or obtener_configuracion()
        self._reloj = reloj or (lambda: datetime.now(UTC))

    # --- Sesión ---------------------------------------------------------------------------------

    def iniciar_sesion(self, documento: str, contrasena: str, *, ip: str) -> SesionEmitida:
        ahora = self._reloj()
        usuario = self._repo.buscar_por_documento(documento)
        if usuario is None:
            verificar_contra_hash_ficticio(contrasena)
            self._registrar("inicioFallido", documento=documento, ip=ip)
            raise CredencialesInvalidasError()

        correcta = verificar_contrasena(usuario.hashContrasena, contrasena)
        try:
            reglas.evaluar_ingreso(
                estado=usuario.estado,
                contrasena_correcta=correcta,
                bloqueado_hasta=usuario.bloqueadoHasta,
                ahora=ahora,
            )
        except IdentidadError:
            if not correcta and not reglas.bloqueo_vigente(usuario.bloqueadoHasta, ahora):
                self._contar_intento_fallido(usuario.id, ahora)
            self._registrar("inicioFallido", documento=documento, ip=ip, usuario_id=usuario.id)
            raise

        self._repo.registrar_ingreso(usuario.id, ahora)
        self._registrar("inicioSesion", documento=documento, ip=ip, usuario_id=usuario.id)
        return self._emitir(usuario.id, usuario.versionSesion, inicio=ahora, csrf=generar_csrf(), ahora=ahora)

    def autenticar(
        self, token: str | None, *, metodo: str, csrf_recibido: str | None
    ) -> tuple[UsuarioAutenticado, SesionEmitida | None]:
        """Valida el token de la cookie; devuelve el usuario y, si corresponde, la sesión renovada."""
        if not token:
            raise SesionInvalidaError()
        ahora = self._reloj()
        try:
            datos = decodificar_token(token, secreto=self._config.secreto_jwt, ahora=ahora)
        except TokenInvalidoError as error:
            raise SesionInvalidaError("Tu sesión venció. Vuelve a ingresar.") from error
        if ahora >= datos.inicio + timedelta(hours=self._config.horas_maximas_sesion):
            raise SesionInvalidaError("Tu sesión venció. Vuelve a ingresar.")

        usuario = self._repo.obtener(uuid.UUID(datos.usuario_id))
        if usuario is None or usuario.estado != "activa" or usuario.versionSesion != datos.version_sesion:
            raise SesionInvalidaError()
        if metodo.upper() in METODOS_MUTADORES and csrf_recibido != datos.csrf:
            raise CsrfInvalidoError()

        autenticado = UsuarioAutenticado(
            id=usuario.id,
            rol=usuario.rol,
            documento=usuario.documento,
            version_sesion=usuario.versionSesion,
            inicio_sesion=datos.inicio,
            csrf=datos.csrf,
        )
        renovada = None
        if debe_renovarse(
            datos,
            ahora=ahora,
            minutos_renovacion=self._config.minutos_renovacion,
            horas_maximas=self._config.horas_maximas_sesion,
        ):
            renovada = self._emitir(
                usuario.id, usuario.versionSesion, inicio=datos.inicio, csrf=datos.csrf, ahora=ahora
            )
        return autenticado, renovada

    def cerrar_sesion(self, usuario: UsuarioAutenticado, *, ip: str) -> None:
        self._repo.incrementar_version_sesion(usuario.id)
        self._registrar("cierreSesion", documento=usuario.documento, ip=ip, usuario_id=usuario.id)

    def cambiar_contrasena(self, usuario: UsuarioAutenticado, actual: str, nueva: str, *, ip: str) -> SesionEmitida:
        registro = self._obtener_o_falla(usuario.id)
        if not verificar_contrasena(registro.hashContrasena, actual):
            raise ContrasenaInvalidaError("La contraseña actual no es correcta.")
        reglas.validar_nueva_contrasena(nueva)
        self._repo.guardar_contrasena(usuario.id, hashear_contrasena(nueva))
        version = self._repo.incrementar_version_sesion(usuario.id)
        self._registrar("cambioContrasena", documento=usuario.documento, ip=ip, usuario_id=usuario.id)
        return self._emitir(usuario.id, version, inicio=usuario.inicio_sesion, csrf=usuario.csrf, ahora=self._reloj())

    def activar_cuenta(self, documento: str, codigo: str, nueva: str, *, acepta_privacidad: bool, ip: str) -> None:
        ahora = self._reloj()
        usuario = self._repo.buscar_por_documento(documento)
        if usuario is None:
            verificar_contra_hash_ficticio(codigo)
            raise CodigoActivacionInvalidoError()
        if reglas.bloqueo_vigente(usuario.bloqueadoHasta, ahora):
            raise CuentaBloqueadaTemporalmenteError()
        try:
            reglas.validar_activacion(estado=usuario.estado, acepta_privacidad=acepta_privacidad)
            reglas.validar_nueva_contrasena(nueva)
            registro = self._repo.ultimo_codigo_sin_usar(usuario.id)
            if registro is None:
                raise CodigoActivacionInvalidoError()
            reglas.validar_codigo_activacion(
                coincide=verificar_contrasena(registro.codigoHash, codigo.strip().upper()),
                usado_en=registro.usadoEn,
                expira_en=registro.expiraEn,
                ahora=ahora,
            )
        except CodigoActivacionInvalidoError:
            self._contar_intento_fallido(usuario.id, ahora)
            raise

        aviso = self._repo.aviso_vigente(ahora.date())
        if aviso is None:
            raise AvisoNoDisponibleError()
        self._repo.guardar_contrasena(usuario.id, hashear_contrasena(nueva))
        self._repo.marcar_codigo_usado(registro.id, ahora)
        self._repo.registrar_aceptacion_aviso(usuario.id, aviso.id, ahora)
        self._repo.cambiar_estado(usuario.id, "activa")
        self._repo.registrar_ingreso(usuario.id, ahora)
        self._registrar("activacion", documento=documento, ip=ip, usuario_id=usuario.id)

    # --- Perfil y aviso -------------------------------------------------------------------------

    def obtener_perfil(self, usuario_id: uuid.UUID) -> UsuarioSesionOut:
        usuario = self._obtener_o_falla(usuario_id)
        perfil: PerfilPersona | None = (
            self._directorio.perfil_de_usuario(self._sesion, usuario.id) if self._directorio else None
        )
        datos: dict[str, Any] = {
            "id": str(usuario.id),
            "dni": usuario.documento,
            "nombres": perfil.nombres if perfil else "",
            "apellidos": perfil.apellidos if perfil else "",
            "rol": etiqueta_rol(usuario.rol),
        }
        if usuario.rol in ROLES_INSTITUCIONALES:
            datos["institucion"] = self._config.nombre_institucion
            datos["alcance"] = self._config.alcance_institucion
        if perfil and perfil.estudiante_id:
            datos["estudiante_id"] = str(perfil.estudiante_id)
            datos["codigo_estudiante"] = perfil.codigo_estudiante
            if self._contexto_escolar:
                ctx = self._contexto_escolar.contexto_estudiantes(self._sesion, [perfil.estudiante_id]).get(
                    perfil.estudiante_id
                )
                if ctx is not None:
                    datos["grado_seccion"] = ctx.grado_seccion
                    datos["tutor"] = ctx.tutor
        if perfil and perfil.personal_id and usuario.rol == "docente":
            datos["docente_id"] = str(perfil.personal_id)
            if self._contexto_escolar:
                datos["secciones_a_cargo"] = self._contexto_escolar.secciones_de_docente(
                    self._sesion, perfil.personal_id
                )
        if perfil and usuario.rol == "apoderado":
            datos["apoderado_id"] = str(perfil.persona_id)
            contextos: dict[uuid.UUID, ContextoEstudiante] = (
                self._contexto_escolar.contexto_estudiantes(self._sesion, [hijo.estudiante_id for hijo in perfil.hijos])
                if self._contexto_escolar and perfil.hijos
                else {}
            )
            datos["hijos_vinculados"] = [
                HijoVinculadoOut(
                    estudiante_id=str(hijo.estudiante_id),
                    codigo=hijo.codigo,
                    nombres=hijo.nombres,
                    apellidos=hijo.apellidos,
                    grado_seccion=contextos[hijo.estudiante_id].grado_seccion
                    if hijo.estudiante_id in contextos
                    else "",
                    iniciales=reglas.iniciales(hijo.nombres, hijo.apellidos),
                    tutor=contextos[hijo.estudiante_id].tutor if hijo.estudiante_id in contextos else "",
                )
                for hijo in perfil.hijos
            ]
        return UsuarioSesionOut(**datos)

    def aviso_vigente(self) -> AvisoPrivacidadOut:
        aviso = self._repo.aviso_vigente(self._reloj().date())
        if aviso is None:
            raise AvisoNoDisponibleError()
        return AvisoPrivacidadOut(
            version=aviso.numeroVersion,
            actualizado_el=aviso.vigenteDesde.isoformat(),
            titulo="Aviso de Privacidad y Protección de Datos Personales",
            contenido=aviso.contenido,
        )

    # --- Operaciones de cuentas (las usa personas) ----------------------------------------------

    def crear_cuenta(self, documento: str, rol: str) -> tuple[uuid.UUID, str]:
        usuario = self._repo.crear_usuario(documento, rol)
        return usuario.id, self._nuevo_codigo(usuario.id)

    def actualizar_cuenta(self, usuario_id: uuid.UUID, *, documento: str, rol: str) -> None:
        self._obtener_o_falla(usuario_id)
        self._repo.actualizar_datos(usuario_id, documento=documento, rol=rol)

    def restablecer_cuenta(self, usuario_id: uuid.UUID) -> str:
        self._obtener_o_falla(usuario_id)
        self._repo.invalidar_codigos(usuario_id, self._reloj())
        self._repo.guardar_contrasena(usuario_id, None)
        self._repo.cambiar_estado(usuario_id, "pendiente")
        self._repo.incrementar_version_sesion(usuario_id)
        return self._nuevo_codigo(usuario_id)

    def cambiar_estado_cuenta(self, usuario_id: uuid.UUID, estado: str) -> str:
        """Bloquea (invalida sesiones) o desbloquea; sin contraseña vuelve a pendiente."""
        usuario = self._obtener_o_falla(usuario_id)
        if estado == "bloqueada":
            resultado = "bloqueada"
            self._repo.incrementar_version_sesion(usuario_id)
        else:
            resultado = "activa" if usuario.hashContrasena else "pendiente"
        self._repo.cambiar_estado(usuario_id, resultado)
        return resultado

    def resumen_cuentas(self, usuario_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, ResumenCuenta]:
        return {
            usuario.id: ResumenCuenta(
                usuario_id=usuario.id,
                documento=usuario.documento,
                rol=usuario.rol,
                estado=usuario.estado,
                ultimo_acceso=usuario.ultimoAcceso,
            )
            for usuario in self._repo.obtener_varios(list(usuario_ids))
        }

    def documento_registrado(self, documento: str) -> bool:
        return self._repo.buscar_por_documento(documento) is not None

    # --- Internos -------------------------------------------------------------------------------

    def _obtener_o_falla(self, usuario_id: uuid.UUID) -> Any:
        usuario = self._repo.obtener(usuario_id)
        if usuario is None:
            raise CuentaNoEncontradaError("No existe la cuenta solicitada.")
        return usuario

    def _contar_intento_fallido(self, usuario_id: uuid.UUID, ahora: datetime) -> None:
        intentos = self._repo.incrementar_intentos(usuario_id)
        _, bloqueado_hasta = reglas.registrar_intento_fallido(
            intentos - 1,
            ahora=ahora,
            maximo=self._config.intentos_maximos,
            minutos_bloqueo=self._config.minutos_bloqueo,
        )
        if bloqueado_hasta is not None:
            self._repo.bloquear_temporalmente(usuario_id, bloqueado_hasta)

    def _nuevo_codigo(self, usuario_id: uuid.UUID) -> str:
        codigo = reglas.generar_codigo_activacion()
        expira = self._reloj() + timedelta(hours=self._config.horas_vigencia_codigo)
        self._repo.crear_codigo(usuario_id, hashear_contrasena(codigo), expira)
        return codigo

    def _emitir(
        self, usuario_id: uuid.UUID, version: int, *, inicio: datetime, csrf: str, ahora: datetime
    ) -> SesionEmitida:
        token, expira = emitir_token(
            usuario_id=str(usuario_id),
            version_sesion=version,
            inicio=inicio,
            csrf=csrf,
            ahora=ahora,
            secreto=self._config.secreto_jwt,
            minutos=self._config.minutos_token,
            horas_maximas=self._config.horas_maximas_sesion,
        )
        return SesionEmitida(token=token, csrf=csrf, expira=expira, usuario_id=usuario_id)

    def _registrar(self, evento: str, *, documento: str, ip: str, usuario_id: uuid.UUID | None = None) -> None:
        """Log estructurado de accesos (RF29, ADR-005); no escribe en la bitácora de cambios."""
        registro_accesos.info(
            json.dumps(
                {
                    "evento": evento,
                    "ocurridoEn": self._reloj().isoformat(),
                    "usuarioId": str(usuario_id) if usuario_id else None,
                    "documento": reglas.enmascarar_documento(documento),
                    "ip": ip,
                },
                ensure_ascii=False,
            )
        )
