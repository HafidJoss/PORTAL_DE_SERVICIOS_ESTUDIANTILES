"""Acceso a datos de personas (persona, estudiante, personal, vinculoApoderado). Sin commit (Unit of Work)."""

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import Estudiante, Persona, Personal, VinculoApoderado


class RepositorioPersonasBD:
    def __init__(self, sesion: Session) -> None:
        self._sesion = sesion

    # --- Personas -------------------------------------------------------------------------------

    def listar_cuentas(self) -> list[Persona]:
        """Personas con cuenta de usuario (las cargadas por nómina sin cuenta no aparecen)."""
        return list(
            self._sesion.scalars(
                select(Persona).where(Persona.usuarioId.is_not(None)).order_by(Persona.creadoEn.desc(), Persona.apellidos)
            )
        )

    def obtener(self, persona_id: uuid.UUID) -> Persona | None:
        return self._sesion.get(Persona, persona_id)

    def persona_de_usuario(self, usuario_id: uuid.UUID) -> Persona | None:
        return self._sesion.scalar(select(Persona).where(Persona.usuarioId == usuario_id))

    def documento_registrado(self, documento: str, excluir_persona_id: uuid.UUID | None = None) -> bool:
        consulta = select(Persona.id).where(Persona.documento == documento)
        if excluir_persona_id is not None:
            consulta = consulta.where(Persona.id != excluir_persona_id)
        return self._sesion.scalar(consulta.limit(1)) is not None

    def crear_persona(self, usuario_id: uuid.UUID | None, documento: str, nombres: str, apellidos: str) -> Persona:
        persona = Persona(usuarioId=usuario_id, documento=documento, nombres=nombres, apellidos=apellidos)
        self._sesion.add(persona)
        self._sesion.flush()
        return persona

    def actualizar_persona(self, persona_id: uuid.UUID, *, documento: str, nombres: str, apellidos: str) -> None:
        persona = self._sesion.get(Persona, persona_id)
        if persona is not None:
            persona.documento, persona.nombres, persona.apellidos = documento, nombres, apellidos
            self._sesion.flush()

    # --- Personal y estudiantes -----------------------------------------------------------------

    def personal_de_persona(self, persona_id: uuid.UUID) -> Personal | None:
        return self._sesion.scalar(select(Personal).where(Personal.personaId == persona_id))

    def estudiante_de_persona(self, persona_id: uuid.UUID) -> Estudiante | None:
        return self._sesion.scalar(select(Estudiante).where(Estudiante.personaId == persona_id))

    def asegurar_personal(self, persona_id: uuid.UUID, cargo: str) -> None:
        personal = self.personal_de_persona(persona_id)
        if personal is None:
            self._sesion.add(Personal(personaId=persona_id, cargo=cargo))
        else:
            personal.cargo, personal.activo = cargo, True
        self._sesion.flush()

    def desactivar_personal(self, persona_id: uuid.UUID) -> None:
        personal = self.personal_de_persona(persona_id)
        if personal is not None:
            personal.activo = False
            self._sesion.flush()

    # --- Vínculo apoderado–estudiante (DA05) ----------------------------------------------------

    def estudiantes_de_apoderado(self, apoderado_id: uuid.UUID) -> set[uuid.UUID]:
        return set(
            self._sesion.scalars(select(VinculoApoderado.estudianteId).where(VinculoApoderado.apoderadoId == apoderado_id))
        )

    def hijos_de_apoderado(self, apoderado_id: uuid.UUID) -> list[tuple[Estudiante, Persona]]:
        filas = self._sesion.execute(
            select(Estudiante, Persona)
            .join(VinculoApoderado, VinculoApoderado.estudianteId == Estudiante.id)
            .join(Persona, Persona.id == Estudiante.personaId)
            .where(VinculoApoderado.apoderadoId == apoderado_id)
            .order_by(Persona.nombres)
        )
        return [(estudiante, persona) for estudiante, persona in filas]

    def contar_menores(self, persona_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
        conteos: dict[uuid.UUID, Any] = dict.fromkeys(persona_ids, 0)
        if not persona_ids:
            return conteos
        filas = self._sesion.execute(
            select(VinculoApoderado.apoderadoId, func.count())
            .where(VinculoApoderado.apoderadoId.in_(persona_ids))
            .group_by(VinculoApoderado.apoderadoId)
        )
        for apoderado_id, total in filas:
            conteos[apoderado_id] = int(total)
        return conteos
