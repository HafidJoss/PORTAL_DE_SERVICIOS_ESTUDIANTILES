"""Reglas puras del módulo de auditoría: filtros, IP, fechas Lima, JSONB y CSV (RF18, RF29, ADR-005)."""

import ipaddress
import json
from collections.abc import Iterable
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from .exceptions import FiltroAuditoriaInvalidoError
from .schemas import EventoAuditoriaOut

TIPOS_EVENTO_AUDITORIA: tuple[str, ...] = (
    "Todos",
    "Calificativo",
    "Nivel",
    "Estado",
    "Libreta",
    "Reapertura",
    "Cuenta",
    "Asignación",
    "Seguridad",
    "Sesión",
)
_TIPOS_VALIDOS = frozenset(TIPOS_EVENTO_AUDITORIA)

_ZONA_LIMA = ZoneInfo("America/Lima")
_MESES_CORTOS_ES: tuple[str, ...] = (
    "ene",
    "feb",
    "mar",
    "abr",
    "may",
    "jun",
    "jul",
    "ago",
    "sep",
    "oct",
    "nov",
    "dic",
)
_ENCABEZADO_CSV: tuple[str, ...] = ("Fecha", "Hora", "Usuario", "Rol", "Evento", "Entidad", "Antes", "Después", "IP")
_IPS_NO_RUTEABLES = frozenset({"desconocida", "testclient"})


def validar_filtro_tipo(tipo: str) -> str:
    """Limpia y valida el filtro de tipo contra el catálogo permitido."""
    limpio = tipo.strip() if isinstance(tipo, str) else ""
    if limpio not in _TIPOS_VALIDOS:
        raise FiltroAuditoriaInvalidoError(
            f"El tipo '{tipo}' no es válido. Valores permitidos: {', '.join(TIPOS_EVENTO_AUDITORIA)}."
        )
    return limpio


def normalizar_ip_para_inet(ip: str | None) -> str | None:
    """Normaliza una IPv4/IPv6 para almacenarla como INET; devuelve None si no es válida."""
    if ip is None:
        return None
    limpia = ip.strip()
    if not limpia or limpia.lower() in _IPS_NO_RUTEABLES:
        return None
    try:
        return str(ipaddress.ip_address(limpia))
    except ValueError:
        return None


def formatear_fecha_hora_lima(ocurrido_en: datetime) -> tuple[str, str]:
    """Convierte una marca temporal a America/Lima y devuelve (fecha corta es, HH:MM:SS)."""
    con_zona = ocurrido_en.replace(tzinfo=UTC) if ocurrido_en.tzinfo is None else ocurrido_en
    local = con_zona.astimezone(_ZONA_LIMA)
    fecha = f"{local.day} {_MESES_CORTOS_ES[local.month - 1]} {local.year}"
    hora = local.strftime("%H:%M:%S")
    return fecha, hora


def empaquetar_valor_jsonb(valor: str | None) -> dict[str, str] | None:
    """Convierte un valor textual de antes/después al payload JSONB persistido."""
    if valor is None:
        return None
    return {"texto": valor}


def desempaquetar_valor_jsonb(payload: dict | None) -> str:
    """Extrae el texto legible de un payload JSONB o devuelve '—' cuando es nulo."""
    if payload is None:
        return "—"
    if "texto" in payload:
        return str(payload["texto"])
    return json.dumps(payload, ensure_ascii=False)


def escapar_celda_csv(valor: str) -> str:
    """Envuelve la celda entre comillas dobles duplicando comillas internas."""
    return '"' + str(valor).replace('"', '""') + '"'


def construir_csv_bitacora(eventos: Iterable[EventoAuditoriaOut]) -> str:
    """Construye el CSV institucional con BOM UTF-8, separador ';' y saltos CRLF."""
    filas: list[tuple[str, ...]] = [_ENCABEZADO_CSV]
    for e in eventos:
        filas.append((e.fecha, e.hora, e.usuario, e.rol, e.tipo, e.entidad, e.antes, e.despues, e.ip))
    cuerpo = "\r\n".join(";".join(escapar_celda_csv(celda) for celda in fila) for fila in filas)
    return "\ufeff" + cuerpo
