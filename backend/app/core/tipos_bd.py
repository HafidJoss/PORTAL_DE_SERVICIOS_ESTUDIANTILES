"""Tipos enumerados que comparte más de un módulo (ADR-008, ADR-010).

Se definen una sola vez para que la metadata no duplique el tipo de PostgreSQL.
"""

from sqlalchemy import Enum

ENUM_NIVEL_EDUCATIVO = Enum("primaria", "secundaria", name="enumNivelEducativo")
