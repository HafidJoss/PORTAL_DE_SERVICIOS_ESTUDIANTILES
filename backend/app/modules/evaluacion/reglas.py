"""Motor CNEB puro bajo patrón Strategy (RF05, RF07, RF08, RF22, RF28, RVM 094-2020 y RVM 048-2024).

No importa FastAPI ni SQLAlchemy: solo reglas puras y deterministas.
"""

import uuid
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Literal

from .exceptions import PeriodoCerradoError, ValidacionCnebError

_ORDEN_NIVEL: dict[str, int] = {"C": 0, "B": 1, "A": 2, "AD": 3}
_NIVEL_POR_ORDEN: tuple[str, ...] = ("C", "B", "A", "AD")
_UI_A_BD: dict[str, str] = {"AD": "ad", "A": "a", "B": "b", "C": "c"}
_BD_A_UI: dict[str, str] = {v: k for k, v in _UI_A_BD.items()}

_SITUACION_UI_A_BD: dict[str, str] = {"PRO": "pro", "PER": "per", "RR": "rr"}
_SITUACION_BD_A_UI: dict[str, str] = {v: k for k, v in _SITUACION_UI_A_BD.items()}

OperacionTrimestre = Literal["seguimiento_diario", "cierre_competencia", "cierre_trimestre"]

_PERMISOS_ETAPA: dict[str, frozenset[OperacionTrimestre]] = {
    "aperturado": frozenset(),
    "enEvaluacion": frozenset({"seguimiento_diario", "cierre_competencia"}),
    "cierrePreliminar": frozenset({"cierre_competencia", "cierre_trimestre"}),
    "cerrado": frozenset(),
}

_NORMALIZAR_ESTADO_TRIMESTRE: dict[str, str] = {
    "aperturado": "aperturado",
    "Aperturado": "aperturado",
    "enEvaluacion": "enEvaluacion",
    "En Evaluación": "enEvaluacion",
    "cierrePreliminar": "cierrePreliminar",
    "Cierre Preliminar": "cierrePreliminar",
    "cerrado": "cerrado",
    "Cerrado": "cerrado",
}


@dataclass(frozen=True)
class EstrategiaNivelEducativo:
    """Reglas de conclusiones descriptivas parametrizadas por nivel educativo (RF22)."""

    nivel_educativo: str
    niveles_conclusion_obligatoria: frozenset[str]
    longitud_minima_conclusion: int = 10
    longitud_minima_doble_c: int = 20


ESTRATEGIAS_CONCLUSION: dict[str, EstrategiaNivelEducativo] = {
    "primaria": EstrategiaNivelEducativo(
        nivel_educativo="Primaria",
        niveles_conclusion_obligatoria=frozenset({"B", "C"}),
    ),
    "secundaria": EstrategiaNivelEducativo(
        nivel_educativo="Secundaria",
        niveles_conclusion_obligatoria=frozenset({"C"}),
    ),
}


@dataclass(frozen=True)
class EvaluacionCompetenciaAnual:
    """Último nivel confirmado de una competencia en el año lectivo (RF28)."""

    competencia_id: uuid.UUID
    nivel: str
    es_transversal: bool = False


def nivel_ui_a_bd(nivel: str) -> str:
    """Valida que el nivel sea CNEB (`AD`, `A`, `B`, `C`) y devuelve el enum en minúsculas."""
    limpio = nivel.strip().upper() if isinstance(nivel, str) else ""
    if limpio not in _UI_A_BD:
        raise ValidacionCnebError(
            f"El calificativo '{nivel}' no pertenece a la escala cualitativa CNEB (AD, A, B, C)."
        )
    return _UI_A_BD[limpio]


def nivel_bd_a_ui(nivel_bd: str) -> str:
    """Convierte el valor del enum `enumNivelLogro` a su código visible (`AD`, `A`, `B`, `C`)."""
    limpio = nivel_bd.strip().lower()
    if limpio not in _BD_A_UI:
        raise ValidacionCnebError(f"Nivel CNEB desconocido en BD: '{nivel_bd}'.")
    return _BD_A_UI[limpio]


def situacion_bd_a_ui(codigo_bd: str) -> str:
    """Convierte `enumSituacionFinal` (`pro`, `per`, `rr`) a su sigla oficial (`PRO`, `PER`, `RR`)."""
    limpio = codigo_bd.strip().lower()
    if limpio not in _SITUACION_BD_A_UI:
        raise ValidacionCnebError(f"Código de situación final desconocido: '{codigo_bd}'.")
    return _SITUACION_BD_A_UI[limpio]


def calcular_mediana_cualitativa(niveles: Iterable[str]) -> str | None:
    """Calcula la mediana cualitativa sobre `C < B < A < AD` sin promedios numéricos (RF07).

    En listas de longitud par `n`, aplica el índice central conservador `(n - 1) // 2`.
    """
    ordenados: list[int] = []
    for nivel in niveles:
        ui = nivel_bd_a_ui(nivel_ui_a_bd(nivel))
        ordenados.append(_ORDEN_NIVEL[ui])
    if not ordenados:
        return None
    ordenados.sort()
    indice = (len(ordenados) - 1) // 2
    return _NIVEL_POR_ORDEN[ordenados[indice]]


def validar_permiso_etapa_trimestre(estado_trimestre: str, operacion: OperacionTrimestre) -> None:
    """Valida si el estado vigente del trimestre admite la operación solicitada (RF05, RF08)."""
    estado_norm = _NORMALIZAR_ESTADO_TRIMESTRE.get(estado_trimestre, "")
    permitidas = _PERMISOS_ETAPA.get(estado_norm, frozenset())
    if operacion not in permitidas:
        raise PeriodoCerradoError(
            f"La operación '{operacion}' no está permitida cuando el trimestre se encuentra en '{estado_trimestre}'."
        )


def validar_conclusion_descriptiva(
    *,
    nivel_educativo: str,
    nivel_actual: str,
    conclusion: str | None,
    nivel_trimestre_anterior: str | None = None,
) -> str:
    """Valida las reglas de conclusión descriptiva según Strategy de nivel educativo y doble C (RF22)."""
    clave = nivel_educativo.strip().lower()
    estrategia = ESTRATEGIAS_CONCLUSION.get(clave)
    if estrategia is None:
        raise ValidacionCnebError(f"Nivel educativo no reconocido para reglas CNEB: '{nivel_educativo}'.")

    nivel_ui = nivel_bd_a_ui(nivel_ui_a_bd(nivel_actual))
    anterior_ui = nivel_bd_a_ui(nivel_ui_a_bd(nivel_trimestre_anterior)) if nivel_trimestre_anterior else None
    texto = (conclusion or "").strip()

    if nivel_ui in estrategia.niveles_conclusion_obligatoria and len(texto) < estrategia.longitud_minima_conclusion:
        raise ValidacionCnebError(
            f"En {estrategia.nivel_educativo}, el nivel '{nivel_ui}' exige una conclusión descriptiva de al menos "
            f"{estrategia.longitud_minima_conclusion} caracteres."
        )

    if nivel_ui == "C" and anterior_ui == "C" and len(texto) < estrategia.longitud_minima_doble_c:
        raise ValidacionCnebError(
            "Ante dos trimestres consecutivos en nivel 'C', debes detallar explícitamente la causa de falta de "
            f"avance (al menos {estrategia.longitud_minima_doble_c} caracteres)."
        )

    return texto


# --- Strategy de Situación Final Anual (RF28, RVM 094-2020 / RVM 048-2024) ----------------------

EstrategiaPromocion = Callable[[list[str]], str]


def _promocion_automatica_guiada(niveles: list[str]) -> str:
    return "pro"


def _promocion_primaria_ciclo(niveles: list[str], *, grado_terminal: bool) -> str:
    total = len(niveles)
    cant_c = sum(1 for n in niveles if n == "C")
    cant_a_ad = sum(1 for n in niveles if n in {"A", "AD"})
    if cant_c * 2 >= total if grado_terminal else cant_c * 2 > total:
        return "per"
    if cant_c == 0 and (cant_a_ad * 2 >= total):
        return "pro"
    return "rr"


def _promocion_secundaria(niveles: list[str], *, grado_quinto: bool) -> str:
    total = len(niveles)
    cant_c = sum(1 for n in niveles if n == "C")
    cant_a_ad = sum(1 for n in niveles if n in {"A", "AD"})
    if cant_c >= 4 or cant_c * 2 >= total:
        return "per"
    if cant_c == 0 and (cant_a_ad * 2 >= total if grado_quinto else True):
        return "pro"
    return "rr"


ESTRATEGIAS_PROMOCION: dict[tuple[str, int], EstrategiaPromocion] = {
    ("primaria", 1): _promocion_automatica_guiada,
    ("primaria", 2): lambda n: _promocion_primaria_ciclo(n, grado_terminal=True),
    ("primaria", 3): lambda n: _promocion_primaria_ciclo(n, grado_terminal=False),
    ("primaria", 4): lambda n: _promocion_primaria_ciclo(n, grado_terminal=True),
    ("primaria", 5): lambda n: _promocion_primaria_ciclo(n, grado_terminal=False),
    ("primaria", 6): lambda n: _promocion_primaria_ciclo(n, grado_terminal=True),
    ("secundaria", 1): lambda n: _promocion_secundaria(n, grado_quinto=False),
    ("secundaria", 2): lambda n: _promocion_secundaria(n, grado_quinto=False),
    ("secundaria", 3): lambda n: _promocion_secundaria(n, grado_quinto=False),
    ("secundaria", 4): lambda n: _promocion_secundaria(n, grado_quinto=False),
    ("secundaria", 5): lambda n: _promocion_secundaria(n, grado_quinto=True),
}


def calcular_situacion_final_anual(
    *,
    nivel_educativo: str,
    grado: int,
    evaluaciones: Iterable[EvaluacionCompetenciaAnual],
) -> str:
    """Determina `pro`, `per` o `rr` evaluando solo competencias curriculares (excluye transversales, RF28)."""
    estrategia = ESTRATEGIAS_PROMOCION.get((nivel_educativo.strip().lower(), grado))
    if estrategia is None:
        raise ValidacionCnebError(f"No existe estrategia de promoción para {nivel_educativo} {grado}.° grado.")

    niveles_curriculares = [
        nivel_bd_a_ui(nivel_ui_a_bd(ev.nivel))
        for ev in evaluaciones
        if not ev.es_transversal
    ]
    if not niveles_curriculares:
        raise ValidacionCnebError("No existen competencias curriculares evaluadas para determinar la situación final.")
    return estrategia(niveles_curriculares)


def validar_situacion_final_manual(codigo: str, sustento: str | None) -> tuple[str, str]:
    """Valida la decisión manual excepcional de situación final con sustento obligatorio >= 10 caracteres (RF28)."""
    limpio = codigo.strip().upper() if isinstance(codigo, str) else ""
    if limpio not in _SITUACION_UI_A_BD:
        raise ValidacionCnebError("La situación final debe ser 'PRO', 'PER' o 'RR'.")
    texto = (sustento or "").strip()
    if len(texto) < 10:
        raise ValidacionCnebError(
            "La decisión manual de situación final exige un sustento obligatorio de al menos 10 caracteres."
        )
    return _SITUACION_UI_A_BD[limpio], texto
