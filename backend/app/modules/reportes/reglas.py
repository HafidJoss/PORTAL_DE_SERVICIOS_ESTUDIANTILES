"""Reglas puras del módulo de reportes: claves de idempotencia, publicación y nombres de archivo."""

import re
import uuid

from .exceptions import CierreIncompletoExportacionError, LibretaNoPublicadaError

_ETIQUETA_SITUACION: dict[str, str] = {
    "PRO": "Promovido de grado",
    "PER": "Permanece en el grado",
    "RR": "Requiere recuperación pedagógica",
}


def clave_idempotencia_libreta(
    *, trimestre_id: uuid.UUID, estudiante_id: uuid.UUID, version_trimestre: int
) -> str:
    """Construye una clave única estable por estudiante, trimestre y versión/reapertura (RF30)."""
    return f"libreta:{trimestre_id}:{estudiante_id}:v{version_trimestre}"[:120]


def clave_idempotencia_exportacion(
    *,
    trimestre_id: uuid.UUID,
    seccion_id: uuid.UUID,
    formato: str,
    alcance: str,
    version_trimestre: int,
) -> str:
    """Construye una clave de idempotencia para exportaciones SIAGIE o Actas (RF16)."""
    return f"exp:{formato}:{alcance}:{trimestre_id}:{seccion_id}:v{version_trimestre}"[:120]


def validar_libreta_publicada(*, publicada: bool, nombre_trimestre: str) -> None:
    """Bloquea con `409` la descarga si Dirección/Admin aún no ha publicado la libreta (RF27)."""
    if not publicada:
        raise LibretaNoPublicadaError(
            f"La libreta de {nombre_trimestre} aún no ha sido publicada para consulta o descarga."
        )


def validar_cierre_completo_para_exportar(*, confirmadas: int, total: int, seccion: str) -> None:
    """Exige que todas las competencias dentro del alcance estén confirmadas antes de exportar (RF16)."""
    if total <= 0 or confirmadas < total:
        raise CierreIncompletoExportacionError(
            f"La sección {seccion} tiene {confirmadas}/{total} competencias confirmadas; "
            "completa y confirma el cierre antes de exportar."
        )


def _slug_seccion(nombre_seccion: str) -> str:
    limpio = re.sub(r"[^A-Za-z0-9]+", "_", nombre_seccion.strip()).strip("_")
    return limpio or "seccion"


def nombre_archivo_libreta(trimestre_numero: int, identificador: str) -> str:
    return f"libreta_T{trimestre_numero}_{identificador}.pdf"


def nombre_archivo_exportacion(formato_ui: str, trimestre_numero: int, nombre_seccion: str) -> str:
    slug = _slug_seccion(nombre_seccion)
    if formato_ui == "acta_preliminar":
        return f"acta_preliminar_T{trimestre_numero}_{slug}.pdf"
    return f"siagie_T{trimestre_numero}_{slug}.xlsx"


def formato_ui_a_bd(formato_ui: str) -> str:
    return "actaPreliminar" if formato_ui == "acta_preliminar" else "excelSiagie"


def etiqueta_situacion_final(codigo: str | None) -> str | None:
    if not codigo:
        return None
    return _ETIQUETA_SITUACION.get(codigo.upper())
