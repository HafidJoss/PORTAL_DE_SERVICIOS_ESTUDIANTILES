"""Acceso a datos de identidad (usuario, codigoActivacion, avisoPrivacidad). Sin commit (Unit of Work)."""

import uuid
from collections.abc import Iterable
from datetime import date, datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .models import AvisoPrivacidad, CodigoActivacion, Usuario


class RepositorioIdentidadBD:
    def __init__(self, sesion: Session) -> None:
        self._sesion = sesion

    # --- Usuarios -------------------------------------------------------------------------------

    def buscar_por_documento(self, documento: str) -> Usuario | None:
        return self._sesion.scalar(select(Usuario).where(Usuario.documento == documento))

    def obtener(self, usuario_id: uuid.UUID) -> Usuario | None:
        return self._sesion.get(Usuario, usuario_id)

    def obtener_varios(self, ids: Iterable[uuid.UUID]) -> list[Usuario]:
        ids = list(ids)
        if not ids:
            return []
        return list(self._sesion.scalars(select(Usuario).where(Usuario.id.in_(ids))))

    def incrementar_intentos(self, usuario_id: uuid.UUID) -> int:
        """Incremento atómico en la base para no perder intentos simultáneos (ADR-004)."""
        total = self._sesion.scalar(
            update(Usuario)
            .where(Usuario.id == usuario_id)
            .values(intentosFallidos=Usuario.intentosFallidos + 1)
            .returning(Usuario.intentosFallidos)
        )
        self._refrescar(usuario_id)
        return int(total)

    def bloquear_temporalmente(self, usuario_id: uuid.UUID, hasta: datetime) -> None:
        self._actualizar(usuario_id, intentosFallidos=0, bloqueadoHasta=hasta)

    def registrar_ingreso(self, usuario_id: uuid.UUID, ahora: datetime) -> None:
        self._actualizar(usuario_id, intentosFallidos=0, bloqueadoHasta=None, ultimoAcceso=ahora)

    def incrementar_version_sesion(self, usuario_id: uuid.UUID) -> int:
        version = self._sesion.scalar(
            update(Usuario)
            .where(Usuario.id == usuario_id)
            .values(versionSesion=Usuario.versionSesion + 1)
            .returning(Usuario.versionSesion)
        )
        self._refrescar(usuario_id)
        return int(version)

    def guardar_contrasena(self, usuario_id: uuid.UUID, hash_contrasena: str | None) -> None:
        self._actualizar(usuario_id, hashContrasena=hash_contrasena)

    def crear_usuario(self, documento: str, rol: str) -> Usuario:
        usuario = Usuario(documento=documento, rol=rol, estado="pendiente")
        self._sesion.add(usuario)
        self._sesion.flush()
        return usuario

    def actualizar_datos(self, usuario_id: uuid.UUID, *, documento: str, rol: str) -> None:
        self._actualizar(usuario_id, documento=documento, rol=rol)

    def cambiar_estado(self, usuario_id: uuid.UUID, estado: str) -> None:
        self._actualizar(usuario_id, estado=estado)

    # --- Códigos de activación ------------------------------------------------------------------

    def ultimo_codigo_sin_usar(self, usuario_id: uuid.UUID) -> CodigoActivacion | None:
        return self._sesion.scalar(
            select(CodigoActivacion)
            .where(CodigoActivacion.usuarioId == usuario_id, CodigoActivacion.usadoEn.is_(None))
            .order_by(CodigoActivacion.creadoEn.desc(), CodigoActivacion.expiraEn.desc())
            .limit(1)
        )

    def crear_codigo(self, usuario_id: uuid.UUID, codigo_hash: str, expira_en: datetime) -> None:
        self._sesion.add(CodigoActivacion(usuarioId=usuario_id, codigoHash=codigo_hash, expiraEn=expira_en))
        self._sesion.flush()

    def invalidar_codigos(self, usuario_id: uuid.UUID, ahora: datetime) -> None:
        self._sesion.execute(
            update(CodigoActivacion)
            .where(
                CodigoActivacion.usuarioId == usuario_id,
                CodigoActivacion.usadoEn.is_(None),
                CodigoActivacion.expiraEn > ahora,
            )
            .values(expiraEn=ahora)
            .execution_options(synchronize_session="fetch")
        )

    def marcar_codigo_usado(self, codigo_id: uuid.UUID, ahora: datetime) -> None:
        codigo = self._sesion.get(CodigoActivacion, codigo_id)
        if codigo is not None:
            codigo.usadoEn = ahora
            self._sesion.flush()

    # --- Aviso de privacidad (RF29) -------------------------------------------------------------

    def aviso_vigente(self, hoy: date) -> AvisoPrivacidad | None:
        return self._sesion.scalar(
            select(AvisoPrivacidad)
            .where(AvisoPrivacidad.vigenteDesde <= hoy)
            .order_by(AvisoPrivacidad.vigenteDesde.desc())
            .limit(1)
        )

    def registrar_aceptacion_aviso(self, usuario_id: uuid.UUID, aviso_id: uuid.UUID, ahora: datetime) -> None:
        self._actualizar(usuario_id, avisoAceptadoId=aviso_id, avisoAceptadoEn=ahora)

    # --- Internos -------------------------------------------------------------------------------

    def _actualizar(self, usuario_id: uuid.UUID, **valores) -> None:
        usuario = self._sesion.get(Usuario, usuario_id)
        if usuario is None:
            return
        for campo, valor in valores.items():
            setattr(usuario, campo, valor)
        self._sesion.flush()

    def _refrescar(self, usuario_id: uuid.UUID) -> None:
        usuario = self._sesion.get(Usuario, usuario_id)
        if usuario is not None:
            self._sesion.refresh(usuario)
