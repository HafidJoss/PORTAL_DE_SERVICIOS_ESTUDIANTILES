"""Reglas puras del módulo de seguimiento: cursor opaco, conteo desde ultimaVisita y métricas RF31."""

import base64
import json
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from .exceptions import CursorInvalidoError


@dataclass(frozen=True)
class ItemOrdenable:
    """Elemento ordenable por `(fecha, id)` para paginación por cursor sin duplicados."""

    id: str
    fecha: datetime
    payload: Any


def codificar_cursor(fecha: datetime, item_id: str) -> str:
    """Codifica un cursor opaco URL-safe a partir de `(fecha, id)`."""
    bruto = json.dumps({"f": fecha.isoformat(), "i": item_id}, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(bruto).decode("ascii")


def decodificar_cursor(cursor: str) -> tuple[datetime, str]:
    """Decodifica y valida un cursor opaco; lanza 422 si está corrupto o incompleto."""
    try:
        datos = json.loads(base64.urlsafe_b64decode(cursor.encode("ascii")).decode("utf-8"))
        fecha = datetime.fromisoformat(datos["f"])
        item_id = str(datos["i"])
        if not item_id:
            raise ValueError("id vacío")
        return fecha, item_id
    except Exception as err:
        raise CursorInvalidoError("El cursor de paginación enviado no es válido.") from err


def paginar_por_cursor(
    items: Iterable[ItemOrdenable],
    *,
    cursor: str | None,
    limite: int = 20,
) -> tuple[list[ItemOrdenable], str | None]:
    """Ordena descendentemente por `(fecha, id)` y aplica paginación estable por cursor."""
    tope = min(max(int(limite), 1), 50)
    ordenados = sorted(items, key=lambda it: (it.fecha, it.id), reverse=True)
    if cursor:
        fecha_c, id_c = decodificar_cursor(cursor)
        ordenados = [it for it in ordenados if (it.fecha, it.id) < (fecha_c, id_c)]

    pagina = ordenados[:tope]
    siguiente = (
        codificar_cursor(pagina[-1].fecha, pagina[-1].id) if len(ordenados) > tope and pagina else None
    )
    return pagina, siguiente


def contar_novedades_sin_ver(fechas: Iterable[datetime], *, ultima_visita: datetime | None) -> int:
    """Cuenta solo los eventos publicados con fecha estrictamente posterior a `ultima_visita` (RF26)."""
    if ultima_visita is None:
        return sum(1 for _ in fechas)
    return sum(1 for f in fechas if f > ultima_visita)


def agregar_avance_seccion(
    *,
    competencias_confirmadas: int,
    competencias_total: int,
    asistencias_presentes: int,
    asistencias_totales: int,
    pendientes_actividades: int,
) -> dict[str, int]:
    """Calcula porcentajes de avance de cierre, asistencia y pendientes sin división por cero (RF31)."""
    avance_pct = round((competencias_confirmadas / competencias_total) * 100) if competencias_total > 0 else 0
    asistencia_pct = round((asistencias_presentes / asistencias_totales) * 100) if asistencias_totales > 0 else 100
    return {
        "porcentaje_avance_cierre": avance_pct,
        "porcentaje_asistencia": asistencia_pct,
        "pendientes_total": max(0, int(pendientes_actividades)),
    }
