"""Registro único de los models.py de los 9 módulos MVP para Alembic y las pruebas de esquema (ADR-008).

Es el único lugar que importa los modelos de todos los módulos.
"""

from app.core.database import Base
from app.modules.asistencia import models as _asistencia  # noqa: F401
from app.modules.auditoria import models as _auditoria  # noqa: F401
from app.modules.evaluacion import models as _evaluacion  # noqa: F401
from app.modules.identidad import models as _identidad  # noqa: F401
from app.modules.institucion import models as _institucion  # noqa: F401
from app.modules.matriculas import models as _matriculas  # noqa: F401
from app.modules.personas import models as _personas  # noqa: F401
from app.modules.reportes import models as _reportes  # noqa: F401
from app.modules.seguimiento import models as _seguimiento  # noqa: F401

metadata = Base.metadata
