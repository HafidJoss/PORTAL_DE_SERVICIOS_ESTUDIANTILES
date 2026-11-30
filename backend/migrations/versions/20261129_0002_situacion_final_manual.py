"""Agrega columnas `esManual` y `decididaPorId` en `situacionFinal` (RF28, ADR-010).

Revisión: 0002
Anterior: 0001
Creada: 2026-11-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "situacionFinal",
        sa.Column("esManual", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.add_column(
        "situacionFinal",
        sa.Column("decididaPorId", sa.Uuid(), nullable=True),
    )
    op.create_foreign_key(
        "fkSituacionFinalDecididaPorIdUsuario",
        "situacionFinal",
        "usuario",
        ["decididaPorId"],
        ["id"],
    )


def downgrade() -> None:
    op.drop_constraint("fkSituacionFinalDecididaPorIdUsuario", "situacionFinal", type_="foreignkey")
    op.drop_column("situacionFinal", "decididaPorId")
    op.drop_column("situacionFinal", "esManual")
