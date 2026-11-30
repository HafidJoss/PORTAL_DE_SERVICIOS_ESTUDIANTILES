"""Capa de negocio de auditoría: bitácora append-only y exportación CSV (RF18, RF29, ADR-005).

No importa FastAPI ni hace commit: cada evento se confirma o revierte junto con la transacción
del caso de uso que lo origina.
"""

import json
import logging
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, Protocol

from app.modules.identidad.service import UsuarioAutenticado

from . import reglas
from .exceptions import PermisoAuditoriaDenegadoError
from .schemas import EventoAuditoriaOut, ListaEventosAuditoriaOut

registro_accesos = logging.getLogger("portal.accesos")

ROLES_BITACORA = frozenset({"administrador", "direccion"})


class RepositorioAuditoria(Protocol):
    """Puerto de persistencia append-only para eventos de auditoría."""

    def insertar(
        self,
        *,
        usuario_id: uuid.UUID | None,
        usuario_nombre: str,
        rol: str,
        tipo: str,
        entidad: str,
        entidad_id: uuid.UUID | None,
        valor_anterior: dict | None,
        valor_nuevo: dict | None,
        ip_origen: str | None,
    ) -> Any: ...

    def listar(self, *, tipo: str | None = None) -> list[Any]: ...


class ServicioAuditoria:
    """Gestiona el registro inalterable, consulta filtrable y exportación CSV de la bitácora."""

    def __init__(
        self,
        repositorio: RepositorioAuditoria,
        *,
        reloj: Callable[[], datetime] | None = None,
    ) -> None:
        self._repo = repositorio
        self._reloj = reloj or (lambda: datetime.now(UTC))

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
    ) -> Any:
        """Inserta un evento de auditoría dentro de la transacción en curso sin hacer commit."""
        return self._repo.insertar(
            usuario_id=usuario_id,
            usuario_nombre=usuario,
            rol=rol,
            tipo=tipo,
            entidad=entidad,
            entidad_id=entidad_id,
            valor_anterior=reglas.empaquetar_valor_jsonb(antes),
            valor_nuevo=reglas.empaquetar_valor_jsonb(despues),
            ip_origen=reglas.normalizar_ip_para_inet(ip),
        )

    def listar(self, actor: UsuarioAutenticado | None = None, *, tipo: str = "Todos") -> ListaEventosAuditoriaOut:
        """Devuelve los eventos persistidos en orden cronológico inverso filtrados por tipo."""
        if actor is not None:
            self._exigir_permiso(actor)
        tipo_valido = reglas.validar_filtro_tipo(tipo)
        filtro_repo = None if tipo_valido == "Todos" else tipo_valido
        filas = self._repo.listar(tipo=filtro_repo)
        eventos = [self._presentar_evento(fila) for fila in filas]
        return ListaEventosAuditoriaOut(tipo_filtro=tipo_valido, total=len(eventos), eventos=eventos)

    def exportar_csv(self, actor: UsuarioAutenticado, *, tipo: str = "Todos", ip: str | None = None) -> bytes:
        """Exporta los eventos filtrados en CSV UTF-8 con BOM y registra la exportación en logs."""
        lista = self.listar(actor, tipo=tipo)
        contenido = reglas.construir_csv_bitacora(lista.eventos)
        registro_accesos.info(
            json.dumps(
                {
                    "evento": "exportacionBitacora",
                    "actor": actor.documento,
                    "rol": actor.rol,
                    "tipo": lista.tipo_filtro,
                    "total": lista.total,
                    "ip": ip or "desconocida",
                    "fecha": self._reloj().isoformat(),
                },
                ensure_ascii=False,
            )
        )
        return contenido.encode("utf-8")

    # --- Internos -------------------------------------------------------------------------------

    @staticmethod
    def _exigir_permiso(actor: UsuarioAutenticado) -> None:
        if actor.rol not in ROLES_BITACORA:
            raise PermisoAuditoriaDenegadoError()

    @staticmethod
    def _presentar_evento(fila: Any) -> EventoAuditoriaOut:
        fecha, hora = reglas.formatear_fecha_hora_lima(fila.ocurridoEn)
        return EventoAuditoriaOut(
            id=str(fila.id),
            fecha=fecha,
            hora=hora,
            usuario=fila.usuarioNombre,
            rol=fila.rol,
            tipo=fila.tipo,
            entidad=fila.entidad,
            antes=reglas.desempaquetar_valor_jsonb(fila.valorAnterior),
            despues=reglas.desempaquetar_valor_jsonb(fila.valorNuevo),
            ip=str(fila.ipOrigen) if fila.ipOrigen is not None else "—",
        )
