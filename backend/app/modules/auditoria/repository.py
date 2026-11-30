"""Repositorio PostgreSQL append-only del módulo de auditoría (RF18, ADR-005, DA03)."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import EventoAuditoria


class RepositorioAuditoriaBD:
    """Persistencia de eventos inmutables de auditoría sobre `eventoAuditoria`."""

    def __init__(self, sesion: Session) -> None:
        self._sesion = sesion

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
    ) -> EventoAuditoria:
        """Inserta y sincroniza un evento en la sesión actual sin confirmar la transacción."""
        evento = EventoAuditoria(
            usuarioId=usuario_id,
            usuarioNombre=usuario_nombre,
            rol=rol,
            tipo=tipo,
            entidad=entidad,
            entidadId=entidad_id,
            valorAnterior=valor_anterior,
            valorNuevo=valor_nuevo,
            ipOrigen=ip_origen,
        )
        self._sesion.add(evento)
        self._sesion.flush()
        return evento

    def listar(self, *, tipo: str | None = None) -> list[EventoAuditoria]:
        """Devuelve los eventos en orden cronológico inverso, opcionalmente filtrados por tipo."""
        consulta = select(EventoAuditoria).order_by(EventoAuditoria.ocurridoEn.desc(), EventoAuditoria.id.desc())
        if tipo and tipo != "Todos":
            consulta = consulta.where(EventoAuditoria.tipo == tipo)
        return list(self._sesion.scalars(consulta).all())
