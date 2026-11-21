"""Capa de negocio de personas: cuentas por DNI y directorio de personas (RF01, RF04, RF14, RF18).

Llama a `identidad.service` para todo lo que toca la tabla `usuario`; nunca accede a ella.
No importa FastAPI ni hace commit.
"""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, Protocol

from sqlalchemy.orm import Session

from app.core.directorio import HijoPerfil, PerfilPersona
from app.core.roles import ROLES_PERSONAL, etiqueta_rol, valor_rol
from app.modules.auditoria.registro_stub import registrar_evento_auditoria
from app.modules.identidad.service import ResumenCuenta, UsuarioAutenticado

from . import reglas
from .exceptions import (
    CuentaDuplicadaError,
    CuentaPersonaNoEncontradaError,
    PermisoCuentaDenegadoError,
)
from .schemas import CuentaCodigoGeneradoOut, CuentaPersonaOut, ListaCuentasPersonasOut

_ETIQUETA_ESTADO = {
    "activa": "Activa",
    "pendiente": "Pendiente de activación",
    "bloqueada": "Bloqueada",
}


class RepositorioPersonas(Protocol):
    def listar_cuentas(self) -> list[Any]: ...
    def obtener(self, persona_id: uuid.UUID) -> Any: ...
    def persona_de_usuario(self, usuario_id: uuid.UUID) -> Any: ...
    def documento_registrado(self, documento: str, excluir_persona_id: uuid.UUID | None = None) -> bool: ...
    def crear_persona(self, usuario_id: uuid.UUID, documento: str, nombres: str, apellidos: str) -> Any: ...
    def actualizar_persona(self, persona_id: uuid.UUID, *, documento: str, nombres: str, apellidos: str) -> None: ...
    def asegurar_personal(self, persona_id: uuid.UUID, cargo: str) -> None: ...
    def desactivar_personal(self, persona_id: uuid.UUID) -> None: ...
    def contar_menores(self, persona_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]: ...


class OperacionesIdentidad(Protocol):
    def crear_cuenta(self, documento: str, rol: str) -> tuple[uuid.UUID, str]: ...
    def actualizar_cuenta(self, usuario_id: uuid.UUID, *, documento: str, rol: str) -> None: ...
    def restablecer_cuenta(self, usuario_id: uuid.UUID) -> str: ...
    def cambiar_estado_cuenta(self, usuario_id: uuid.UUID, estado: str) -> str: ...
    def resumen_cuentas(self, usuario_ids: list[uuid.UUID]) -> dict[uuid.UUID, ResumenCuenta]: ...
    def documento_registrado(self, documento: str) -> bool: ...


def _nombre(persona: Any) -> str:
    return f"{persona.nombres} {persona.apellidos}".strip()


class ServicioPersonas:
    def __init__(
        self,
        repositorio: RepositorioPersonas,
        identidad: OperacionesIdentidad,
        *,
        auditor: Callable[..., Any] = registrar_evento_auditoria,
        reloj: Callable[[], datetime] | None = None,
    ) -> None:
        self._repo = repositorio
        self._identidad = identidad
        self._auditor = auditor
        self._reloj = reloj or (lambda: datetime.now(UTC))

    # --- Consultas ------------------------------------------------------------------------------

    def listar(self, actor: UsuarioAutenticado, *, estado: str, rol: str, q: str) -> ListaCuentasPersonasOut:
        self._exigir_gestor(actor)
        personas = self._repo.listar_cuentas()
        resumenes = self._identidad.resumen_cuentas([p.usuarioId for p in personas])
        menores = self._repo.contar_menores([p.id for p in personas])
        cuentas = [
            self._presentar(persona, resumenes[persona.usuarioId], menores.get(persona.id, 0))
            for persona in sorted(personas, key=lambda p: (-p.creadoEn.timestamp(), p.apellidos))
            if persona.usuarioId in resumenes
        ]
        busqueda = q.strip().lower()
        filtradas = [
            c
            for c in cuentas
            if (estado == "todas" or c.estado == estado)
            and (rol == "Todos" or c.rol == rol)
            and (not busqueda or busqueda in c.nombre.lower() or busqueda in c.dni)
        ]
        return ListaCuentasPersonasOut(
            total=len(cuentas),
            activas=sum(c.estado == "activa" for c in cuentas),
            pendientes=sum(c.estado == "pendiente" for c in cuentas),
            bloqueadas=sum(c.estado == "bloqueada" for c in cuentas),
            cuentas=filtradas,
        )

    # --- Alta y edición -------------------------------------------------------------------------

    def crear(self, actor: UsuarioAutenticado, *, nombre: str, dni: str, rol: str, ip: str) -> CuentaCodigoGeneradoOut:
        self._exigir_permiso(actor, rol)
        nombre, dni, rol = reglas.validar_datos_cuenta(
            nombre=nombre, dni=dni, rol=rol, dnis_existentes=self._documentos_ocupados(dni)
        )
        valor = valor_rol(rol)
        usuario_id, codigo = self._identidad.crear_cuenta(dni, valor)
        nombres, apellidos = reglas.separar_nombre_completo(nombre)
        persona = self._repo.crear_persona(usuario_id, dni, nombres, apellidos)
        if valor in ROLES_PERSONAL:
            self._repo.asegurar_personal(persona.id, valor)

        self._auditar(actor, entidad=f"Cuenta de {nombre} ({rol})", antes="—", despues="Creada", ip=ip)
        cuenta = self._presentar_por_id(persona.id, codigo=codigo)
        return CuentaCodigoGeneradoOut(cuenta=cuenta, codigo_activacion=codigo, mensaje=f"Cuenta creada. Código de activación: {codigo}")

    def editar(
        self, actor: UsuarioAutenticado, persona_id: uuid.UUID, *, nombre: str, dni: str, rol: str, ip: str
    ) -> CuentaPersonaOut:
        persona, resumen = self._cuenta(persona_id)
        rol_actual = etiqueta_rol(resumen.rol)
        reglas.validar_cuenta_modificable(rol_actual)
        self._exigir_permiso(actor, rol_actual)
        self._exigir_permiso(actor, rol)
        nombre, dni, rol = reglas.validar_datos_cuenta(
            nombre=nombre, dni=dni, rol=rol, dnis_existentes=self._documentos_ocupados(dni, excluir=persona)
        )

        nombre_actual = _nombre(persona)
        if nombre_actual != nombre:
            self._auditar(actor, entidad=f"Cuenta de {nombre} · Nombre", antes=nombre_actual, despues=nombre, ip=ip)
        if persona.documento != dni:
            self._auditar(actor, entidad=f"Cuenta de {nombre} · DNI", antes=persona.documento, despues=dni, ip=ip)
        if rol_actual != rol:
            self._auditar(actor, entidad=f"Cuenta de {nombre} · Rol", antes=rol_actual, despues=rol, ip=ip)

        nombres, apellidos = reglas.separar_nombre_completo(nombre)
        self._repo.actualizar_persona(persona.id, documento=dni, nombres=nombres, apellidos=apellidos)
        valor = valor_rol(rol)
        self._identidad.actualizar_cuenta(persona.usuarioId, documento=dni, rol=valor)
        if valor in ROLES_PERSONAL:
            self._repo.asegurar_personal(persona.id, valor)
        else:
            self._repo.desactivar_personal(persona.id)
        return self._presentar_por_id(persona.id)

    # --- Restablecimiento y bloqueo -------------------------------------------------------------

    def restablecer(self, actor: UsuarioAutenticado, persona_id: uuid.UUID, *, ip: str) -> CuentaCodigoGeneradoOut:
        if actor.rol != "administrador":
            raise PermisoCuentaDenegadoError("Solo el Administrador restablece contraseñas (RF14).")
        persona, resumen = self._cuenta(persona_id)
        rol = etiqueta_rol(resumen.rol)
        reglas.validar_cuenta_modificable(rol)

        codigo = self._identidad.restablecer_cuenta(persona.usuarioId)
        motivo = "Nuevo código de activación" if resumen.estado == "pendiente" else "Contraseña restablecida"
        self._auditar(
            actor, entidad=f"Cuenta de {_nombre(persona)} ({rol})", antes=_ETIQUETA_ESTADO[resumen.estado], despues=motivo, ip=ip
        )
        cuenta = self._presentar_por_id(persona.id, codigo=codigo)
        return CuentaCodigoGeneradoOut(cuenta=cuenta, codigo_activacion=codigo, mensaje=f"Código generado para {_nombre(persona)}: {codigo}")

    def cambiar_estado(self, actor: UsuarioAutenticado, persona_id: uuid.UUID, estado: str, *, ip: str) -> CuentaPersonaOut:
        persona, resumen = self._cuenta(persona_id)
        rol = etiqueta_rol(resumen.rol)
        reglas.validar_cuenta_modificable(rol)
        self._exigir_permiso(actor, rol)

        resultado = self._identidad.cambiar_estado_cuenta(persona.usuarioId, estado)
        self._auditar(
            actor,
            entidad=f"Cuenta de {_nombre(persona)}",
            antes=_ETIQUETA_ESTADO[resumen.estado],
            despues=_ETIQUETA_ESTADO[resultado],
            ip=ip,
        )
        return self._presentar_por_id(persona.id)

    # --- Internos -------------------------------------------------------------------------------

    def _exigir_gestor(self, actor: UsuarioAutenticado) -> None:
        if etiqueta_rol(actor.rol) not in reglas.ROLES_GESTORES:
            raise PermisoCuentaDenegadoError("Tu rol no puede gestionar cuentas y roles.")

    def _exigir_permiso(self, actor: UsuarioAutenticado, rol_objetivo: str) -> None:
        self._exigir_gestor(actor)
        if not reglas.puede_gestionar_rol(etiqueta_rol(actor.rol), rol_objetivo):
            raise PermisoCuentaDenegadoError(f"Tu rol no puede gestionar cuentas de rol {rol_objetivo}.")

    def _cuenta(self, persona_id: uuid.UUID) -> tuple[Any, ResumenCuenta]:
        persona = self._repo.obtener(persona_id)
        resumen = self._identidad.resumen_cuentas([persona.usuarioId]).get(persona.usuarioId) if persona and persona.usuarioId else None
        if persona is None or resumen is None:
            raise CuentaPersonaNoEncontradaError("No existe la cuenta solicitada.")
        return persona, resumen

    def _documentos_ocupados(self, dni: str, excluir: Any = None) -> list[str]:
        dni = dni.strip()
        ocupado = self._repo.documento_registrado(dni, excluir.id if excluir else None)
        if excluir is None or dni != excluir.documento:
            ocupado = ocupado or self._identidad.documento_registrado(dni)
        if ocupado:
            return [dni]
        return []

    def _presentar_por_id(self, persona_id: uuid.UUID, codigo: str | None = None) -> CuentaPersonaOut:
        persona, resumen = self._cuenta(persona_id)
        menores = self._repo.contar_menores([persona.id]).get(persona.id, 0)
        return self._presentar(persona, resumen, menores, codigo=codigo)

    def _presentar(self, persona: Any, resumen: ResumenCuenta, menores: int, codigo: str | None = None) -> CuentaPersonaOut:
        extra = ""
        if resumen.rol == "apoderado" and menores:
            extra = f" · {menores} {'menor' if menores == 1 else 'menores'}"
        return CuentaPersonaOut(
            id=str(persona.id),
            nombre=_nombre(persona),
            dni=persona.documento,
            rol=etiqueta_rol(resumen.rol),
            estado=resumen.estado,
            ultimo_acceso=reglas.formatear_ultimo_acceso(resumen.ultimo_acceso, ahora=self._reloj()),
            extra=extra,
            codigo_activacion=codigo,
        )

    def _auditar(self, actor: UsuarioAutenticado, *, entidad: str, antes: str, despues: str, ip: str) -> None:
        persona = self._repo.persona_de_usuario(actor.id)
        self._auditor(
            tipo="Cuenta",
            entidad=entidad,
            antes=antes,
            despues=despues,
            usuario=_nombre(persona) if persona else actor.documento,
            rol=etiqueta_rol(actor.rol),
            ip=ip,
        )


class DirectorioPersonasBD:
    """Implementación de `core.directorio.DirectorioPersonas` sobre las tablas de personas."""

    def perfil_de_usuario(self, sesion: Session, usuario_id: uuid.UUID) -> PerfilPersona | None:
        from .repository import RepositorioPersonasBD

        repositorio = RepositorioPersonasBD(sesion)
        persona = repositorio.persona_de_usuario(usuario_id)
        if persona is None:
            return None
        estudiante = repositorio.estudiante_de_persona(persona.id)
        personal = repositorio.personal_de_persona(persona.id)
        return PerfilPersona(
            persona_id=persona.id,
            nombres=persona.nombres,
            apellidos=persona.apellidos,
            estudiante_id=estudiante.id if estudiante else None,
            codigo_estudiante=estudiante.codigoSiagie if estudiante else None,
            personal_id=personal.id if personal else None,
            hijos=[
                HijoPerfil(estudiante_id=hijo.id, codigo=hijo.codigoSiagie, nombres=datos.nombres, apellidos=datos.apellidos)
                for hijo, datos in repositorio.hijos_de_apoderado(persona.id)
            ],
        )

    def estudiantes_de_apoderado(self, sesion: Session, apoderado_id: uuid.UUID) -> set[uuid.UUID]:
        from .repository import RepositorioPersonasBD

        return RepositorioPersonasBD(sesion).estudiantes_de_apoderado(apoderado_id)
