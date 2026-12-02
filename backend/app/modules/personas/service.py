"""Capa de negocio de personas: cuentas por DNI y directorio de personas (RF01, RF04, RF14, RF18).

Llama a `identidad.service` para todo lo que toca la tabla `usuario`; nunca accede a ella.
No importa FastAPI ni hace commit.
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol

from sqlalchemy.orm import Session

from app.core.directorio import HijoPerfil, PerfilPersona, PersonalActivo, ResumenCuentasDirectorio
from app.core.ocupacion import ContextoEstudiante, obtener_contexto_escolar
from app.core.roles import ROLES_PERSONAL, etiqueta_rol, valor_rol
from app.modules.identidad.service import ResumenCuenta, UsuarioAutenticado

from . import reglas
from .exceptions import (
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
    def obtener_estudiantes_de_personas(self, persona_ids: list[uuid.UUID]) -> dict[uuid.UUID, Any]: ...
    def obtener_datos_estudiantes(self, estudiante_ids: list[uuid.UUID]) -> list[tuple[Any, Any, str]]: ...


class RegistradorAuditoria(Protocol):
    """Puerto compatible con `ServicioAuditoria` para auditoría atómica en la misma transacción."""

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
    ) -> Any: ...


@dataclass(frozen=True)
class InfoEstudiante:
    """Resumen básico de un estudiante y su apoderado principal para consumo entre módulos."""

    estudiante_id: uuid.UUID
    persona_id: uuid.UUID
    nombre_completo: str
    documento: str
    codigo_siagie: str
    apoderado_principal: str


class _AuditoriaNula:
    """Respaldo neutro cuando el servicio se instancia en pruebas sin registrador de auditoría."""

    def registrar(self, **_: Any) -> None:
        return None


class _AdaptadorAuditorCallable:
    """Adaptador temporal para llamadas legadas que inyectan una función auditora."""

    def __init__(self, funcion: Callable[..., Any]) -> None:
        self._funcion = funcion

    def registrar(self, **kwargs: Any) -> Any:
        return self._funcion(**kwargs)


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
        auditoria: RegistradorAuditoria | None = None,
        auditor: Callable[..., Any] | None = None,
        sesion: Session | None = None,
        reloj: Callable[[], datetime] | None = None,
    ) -> None:
        self._repo = repositorio
        self._identidad = identidad
        if auditoria is not None:
            self._auditoria: RegistradorAuditoria = auditoria
        elif auditor is not None:
            self._auditoria = _AdaptadorAuditorCallable(auditor)
        else:
            self._auditoria = _AuditoriaNula()
        self._sesion = sesion
        self._reloj = reloj or (lambda: datetime.now(UTC))

    # --- Consultas ------------------------------------------------------------------------------

    def listar(self, actor: UsuarioAutenticado, *, estado: str, rol: str, q: str) -> ListaCuentasPersonasOut:
        self._exigir_gestor(actor)
        personas = self._repo.listar_cuentas()
        resumenes = self._identidad.resumen_cuentas([p.usuarioId for p in personas])
        menores = self._repo.contar_menores([p.id for p in personas])
        estudiantes = [p for p in personas if p.usuarioId in resumenes and resumenes[p.usuarioId].rol == "estudiante"]
        contextos = self._contextos_estudiantes(estudiantes)
        cuentas = [
            self._presentar(
                persona,
                resumenes[persona.usuarioId],
                menores.get(persona.id, 0),
                contexto=contextos.get(persona.id),
            )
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

    def datos_estudiantes(self, estudiante_ids: list[uuid.UUID]) -> dict[uuid.UUID, InfoEstudiante]:
        """Devuelve ficha nominal y apoderado principal indexada por `estudiante_id`."""
        if not estudiante_ids:
            return {}
        return {
            estudiante.id: InfoEstudiante(
                estudiante_id=estudiante.id,
                persona_id=persona.id,
                nombre_completo=_nombre(persona),
                documento=persona.documento,
                codigo_siagie=estudiante.codigoSiagie,
                apoderado_principal=apoderado_principal,
            )
            for estudiante, persona, apoderado_principal in self._repo.obtener_datos_estudiantes(estudiante_ids)
        }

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

        self._auditar(
            actor,
            entidad=f"Cuenta de {nombre} ({rol})",
            antes="—",
            despues="Creada",
            ip=ip,
            entidad_id=persona.id,
        )
        cuenta = self._presentar_por_id(persona.id, codigo=codigo)
        return CuentaCodigoGeneradoOut(
            cuenta=cuenta, codigo_activacion=codigo, mensaje=f"Cuenta creada. Código de activación: {codigo}"
        )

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
            self._auditar(
                actor,
                entidad=f"Cuenta de {nombre} · Nombre",
                antes=nombre_actual,
                despues=nombre,
                ip=ip,
                entidad_id=persona.id,
            )
        if persona.documento != dni:
            self._auditar(
                actor,
                entidad=f"Cuenta de {nombre} · DNI",
                antes=persona.documento,
                despues=dni,
                ip=ip,
                entidad_id=persona.id,
            )
        if rol_actual != rol:
            self._auditar(
                actor,
                entidad=f"Cuenta de {nombre} · Rol",
                antes=rol_actual,
                despues=rol,
                ip=ip,
                entidad_id=persona.id,
            )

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
            actor,
            entidad=f"Cuenta de {_nombre(persona)} ({rol})",
            antes=_ETIQUETA_ESTADO[resumen.estado],
            despues=motivo,
            ip=ip,
            entidad_id=persona.id,
        )
        cuenta = self._presentar_por_id(persona.id, codigo=codigo)
        return CuentaCodigoGeneradoOut(
            cuenta=cuenta, codigo_activacion=codigo, mensaje=f"Código generado para {_nombre(persona)}: {codigo}"
        )

    def cambiar_estado(
        self, actor: UsuarioAutenticado, persona_id: uuid.UUID, estado: str, *, ip: str
    ) -> CuentaPersonaOut:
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
            entidad_id=persona.id,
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
        resumen = (
            self._identidad.resumen_cuentas([persona.usuarioId]).get(persona.usuarioId)
            if persona and persona.usuarioId
            else None
        )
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

    def _contextos_estudiantes(self, personas_estudiantes: list[Any]) -> dict[uuid.UUID, ContextoEstudiante]:
        if self._sesion is None or not personas_estudiantes:
            return {}
        estudiantes_por_persona = self._repo.obtener_estudiantes_de_personas([p.id for p in personas_estudiantes])
        if not estudiantes_por_persona:
            return {}
        contextos = obtener_contexto_escolar().contexto_estudiantes(
            self._sesion,
            [est.id for est in estudiantes_por_persona.values()],
        )
        return {
            persona_id: contextos[est.id]
            for persona_id, est in estudiantes_por_persona.items()
            if est.id in contextos
        }

    def _presentar_por_id(self, persona_id: uuid.UUID, codigo: str | None = None) -> CuentaPersonaOut:
        persona, resumen = self._cuenta(persona_id)
        menores = self._repo.contar_menores([persona.id]).get(persona.id, 0)
        contexto = self._contextos_estudiantes([persona] if resumen.rol == "estudiante" else []).get(persona.id)
        return self._presentar(persona, resumen, menores, contexto=contexto, codigo=codigo)

    def _presentar(
        self,
        persona: Any,
        resumen: ResumenCuenta,
        menores: int,
        *,
        contexto: ContextoEstudiante | None = None,
        codigo: str | None = None,
    ) -> CuentaPersonaOut:
        extra = ""
        if resumen.rol == "apoderado" and menores:
            extra = f" · {menores} {'menor' if menores == 1 else 'menores'}"
        elif resumen.rol == "estudiante" and contexto is not None and contexto.grado_seccion:
            extra = f" · {contexto.grado_seccion}"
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

    def _auditar(
        self,
        actor: UsuarioAutenticado,
        *,
        entidad: str,
        antes: str,
        despues: str,
        ip: str,
        entidad_id: uuid.UUID | None = None,
    ) -> None:
        persona = self._repo.persona_de_usuario(actor.id)
        self._auditoria.registrar(
            tipo="Cuenta",
            entidad=entidad,
            antes=antes,
            despues=despues,
            usuario=_nombre(persona) if persona else actor.documento,
            rol=etiqueta_rol(actor.rol),
            ip=ip,
            usuario_id=actor.id,
            entidad_id=entidad_id,
        )


class _IdentidadNula:
    """Respaldo neutro cuando `ServicioPersonas` se instancia solo para lectura de fichas."""

    def crear_cuenta(self, documento: str, rol: str) -> tuple[uuid.UUID, str]:
        raise NotImplementedError("ServicioPersonas en modo solo lectura no gestiona cuentas.")

    def actualizar_cuenta(self, usuario_id: uuid.UUID, *, documento: str, rol: str) -> None:
        raise NotImplementedError("ServicioPersonas en modo solo lectura no gestiona cuentas.")

    def restablecer_cuenta(self, usuario_id: uuid.UUID) -> str:
        raise NotImplementedError("ServicioPersonas en modo solo lectura no gestiona cuentas.")

    def cambiar_estado_cuenta(self, usuario_id: uuid.UUID, estado: str) -> str:
        raise NotImplementedError("ServicioPersonas en modo solo lectura no gestiona cuentas.")

    def resumen_cuentas(self, usuario_ids: list[uuid.UUID]) -> dict[uuid.UUID, ResumenCuenta]:
        return {}

    def documento_registrado(self, documento: str) -> bool:
        return False


def crear_servicio_personas_lectura(sesion: Session) -> ServicioPersonas:
    """Construye `ServicioPersonas` para consultas entre módulos sin exponer `personas.repository`."""
    from .repository import RepositorioPersonasBD

    return ServicioPersonas(RepositorioPersonasBD(sesion), _IdentidadNula(), sesion=sesion)


class DirectorioPersonasBD:
    """Implementación de `core.directorio.DirectorioPersonas` sobre las tablas de personas."""

    def __init__(self, proveedor_identidad: Callable[[Session], OperacionesIdentidad] | None = None) -> None:
        self._proveedor_identidad = proveedor_identidad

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
                HijoPerfil(
                    estudiante_id=hijo.id, codigo=hijo.codigoSiagie, nombres=datos.nombres, apellidos=datos.apellidos
                )
                for hijo, datos in repositorio.hijos_de_apoderado(persona.id)
            ],
        )

    def estudiantes_de_apoderado(self, sesion: Session, apoderado_id: uuid.UUID) -> set[uuid.UUID]:
        from .repository import RepositorioPersonasBD

        return RepositorioPersonasBD(sesion).estudiantes_de_apoderado(apoderado_id)

    def listar_personal_activo(
        self, sesion: Session, cargos: tuple[str, ...] | None = None
    ) -> list[PersonalActivo]:
        from .repository import RepositorioPersonasBD

        return [
            PersonalActivo(
                personal_id=personal.id,
                persona_id=persona.id,
                nombre_completo=_nombre(persona),
                cargo=personal.cargo,
            )
            for personal, persona in RepositorioPersonasBD(sesion).listar_personal_activo(cargos)
        ]

    def resumen_estados_cuentas(self, sesion: Session) -> ResumenCuentasDirectorio:
        from .repository import RepositorioPersonasBD

        usuario_ids = [p.usuarioId for p in RepositorioPersonasBD(sesion).listar_cuentas() if p.usuarioId is not None]
        if not usuario_ids or self._proveedor_identidad is None:
            return ResumenCuentasDirectorio(activas=0, pendientes=0, bloqueadas=0)
        resumenes = self._proveedor_identidad(sesion).resumen_cuentas(usuario_ids)
        return ResumenCuentasDirectorio(
            activas=sum(1 for r in resumenes.values() if r.estado == "activa"),
            pendientes=sum(1 for r in resumenes.values() if r.estado == "pendiente"),
            bloqueadas=sum(1 for r in resumenes.values() if r.estado == "bloqueada"),
        )
