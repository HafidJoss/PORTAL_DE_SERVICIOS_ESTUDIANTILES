"""Acceso a datos de personas (persona, estudiante, personal, vinculoApoderado). Sin commit (Unit of Work)."""

import uuid
from typing import Any

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .exceptions import FichaEstudianteConflictoError, VinculoConflictoError
from .models import Estudiante, Persona, Personal, VinculoApoderado


class RepositorioPersonasBD:
    def __init__(self, sesion: Session) -> None:
        self._sesion = sesion

    # --- Personas -------------------------------------------------------------------------------

    def listar_cuentas(self) -> list[Persona]:
        """Personas con cuenta de usuario (las cargadas por nómina sin cuenta no aparecen)."""
        return list(
            self._sesion.scalars(
                select(Persona)
                .where(Persona.usuarioId.is_not(None))
                .order_by(Persona.creadoEn.desc(), Persona.apellidos)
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

    def estudiante_por_persona(self, persona_id: uuid.UUID) -> Estudiante | None:
        return self.estudiante_de_persona(persona_id)

    def estudiante_por_codigo(self, codigo_siagie: str) -> Estudiante | None:
        return self._sesion.scalar(select(Estudiante).where(Estudiante.codigoSiagie == codigo_siagie))

    def crear_estudiante(self, persona_id: uuid.UUID, codigo_siagie: str) -> Estudiante:
        estudiante = Estudiante(personaId=persona_id, codigoSiagie=codigo_siagie)
        try:
            with self._sesion.begin_nested():
                self._sesion.add(estudiante)
                self._sesion.flush()
        except IntegrityError as error:
            raise FichaEstudianteConflictoError(
                f"No se pudo registrar la ficha con el código SIAGIE {codigo_siagie} por conflicto de unicidad."
            ) from error
        return estudiante

    def listar_personas_estudiante(self) -> list[Persona]:
        """Devuelve todas las personas con cuenta de usuario ordenadas alfabéticamente para filtrar por rol."""
        return list(
            self._sesion.scalars(
                select(Persona)
                .where(Persona.usuarioId.is_not(None))
                .order_by(Persona.nombres, Persona.apellidos)
            )
        )

    def listar_personal_activo(self, cargos: tuple[str, ...] | None = None) -> list[tuple[Personal, Persona]]:
        """Lista el personal activo junto con sus datos personales, filtrado opcionalmente por cargo."""
        consulta = (
            select(Personal, Persona)
            .join(Persona, Persona.id == Personal.personaId)
            .where(Personal.activo.is_(True))
            .order_by(Persona.apellidos, Persona.nombres)
        )
        if cargos is not None:
            if not cargos:
                return []
            consulta = consulta.where(Personal.cargo.in_(cargos))
        return [(personal, persona) for personal, persona in self._sesion.execute(consulta)]

    def obtener_estudiantes_de_personas(self, persona_ids: list[uuid.UUID]) -> dict[uuid.UUID, Estudiante]:
        """Devuelve `{persona_id: Estudiante}` para las personas que tienen fila de estudiante."""
        if not persona_ids:
            return {}
        estudiantes = self._sesion.scalars(select(Estudiante).where(Estudiante.personaId.in_(persona_ids)))
        return {est.personaId: est for est in estudiantes}

    def obtener_datos_estudiantes(self, estudiante_ids: list[uuid.UUID]) -> list[tuple[Estudiante, Persona, str]]:
        """Devuelve `(estudiante, persona, apoderado_principal)` priorizando `esPrincipal DESC, creadoEn ASC`."""
        if not estudiante_ids:
            return []
        filas_estudiantes = list(
            self._sesion.execute(
                select(Estudiante, Persona)
                .join(Persona, Persona.id == Estudiante.personaId)
                .where(Estudiante.id.in_(estudiante_ids))
                .order_by(Persona.apellidos, Persona.nombres)
            )
        )
        vinculos = self._sesion.execute(
            select(VinculoApoderado.estudianteId, Persona)
            .join(Persona, Persona.id == VinculoApoderado.apoderadoId)
            .where(VinculoApoderado.estudianteId.in_(estudiante_ids))
            .order_by(
                VinculoApoderado.estudianteId,
                VinculoApoderado.esPrincipal.desc(),
                VinculoApoderado.creadoEn.asc(),
            )
        )
        apoderados: dict[uuid.UUID, str] = {}
        for estudiante_id, persona_apoderado in vinculos:
            if estudiante_id not in apoderados:
                apoderados[estudiante_id] = f"{persona_apoderado.nombres} {persona_apoderado.apellidos}".strip()
        return [
            (estudiante, persona, apoderados.get(estudiante.id, "Sin apoderado vinculado"))
            for estudiante, persona in filas_estudiantes
        ]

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
            self._sesion.scalars(
                select(VinculoApoderado.estudianteId).where(VinculoApoderado.apoderadoId == apoderado_id)
            )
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

    def obtener_vinculo(self, apoderado_id: uuid.UUID, estudiante_id: uuid.UUID) -> VinculoApoderado | None:
        return self._sesion.scalar(
            select(VinculoApoderado).where(
                VinculoApoderado.apoderadoId == apoderado_id,
                VinculoApoderado.estudianteId == estudiante_id,
            )
        )

    def crear_vinculo(
        self,
        apoderado_id: uuid.UUID,
        estudiante_id: uuid.UUID,
        *,
        parentesco: str,
        es_principal: bool,
    ) -> VinculoApoderado:
        vinculo = VinculoApoderado(
            apoderadoId=apoderado_id,
            estudianteId=estudiante_id,
            parentesco=parentesco,
            esPrincipal=es_principal,
        )
        try:
            with self._sesion.begin_nested():
                self._sesion.add(vinculo)
                self._sesion.flush()
        except IntegrityError as error:
            raise VinculoConflictoError("El apoderado ya se encuentra vinculado con este estudiante.") from error
        return vinculo

    def eliminar_vinculo(self, apoderado_id: uuid.UUID, estudiante_id: uuid.UUID) -> bool:
        resultado = self._sesion.execute(
            delete(VinculoApoderado).where(
                VinculoApoderado.apoderadoId == apoderado_id,
                VinculoApoderado.estudianteId == estudiante_id,
            )
        )
        self._sesion.flush()
        return (resultado.rowcount or 0) > 0

    def desmarcar_principales(self, estudiante_id: uuid.UUID) -> None:
        self._sesion.execute(
            update(VinculoApoderado)
            .where(VinculoApoderado.estudianteId == estudiante_id, VinculoApoderado.esPrincipal.is_(True))
            .values(esPrincipal=False)
        )
        self._sesion.flush()

    def listar_vinculos_de_apoderado(
        self, apoderado_id: uuid.UUID
    ) -> list[tuple[VinculoApoderado, Estudiante, Persona]]:
        filas = self._sesion.execute(
            select(VinculoApoderado, Estudiante, Persona)
            .join(Estudiante, Estudiante.id == VinculoApoderado.estudianteId)
            .join(Persona, Persona.id == Estudiante.personaId)
            .where(VinculoApoderado.apoderadoId == apoderado_id)
            .order_by(Persona.apellidos, Persona.nombres)
        )
        return [(vinculo, estudiante, persona) for vinculo, estudiante, persona in filas]
