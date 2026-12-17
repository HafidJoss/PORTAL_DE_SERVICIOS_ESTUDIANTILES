"""Reglas de negocio puras para el ciclo de vida de trimestres y catálogo escolar (RF03–RF05, RF27, RF30)."""

from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Literal

from .exceptions import (
    AnioLectivoDuplicadoError,
    AreaConAsignacionesError,
    DatosCatalogoInvalidosError,
    DatosReaperturaInvalidosError,
    PermisoInstitucionDenegadoError,
    SeccionConEstudiantesError,
    SeccionDuplicadaError,
    TransicionTrimestreInvalidaError,
)

EstadoTrimestreLiteral = Literal[
    "Aperturado",
    "En Evaluación",
    "Cierre Preliminar",
    "Cerrado",
]

AccionTrimestreLiteral = Literal[
    "iniciar_evaluacion",
    "cierre_preliminar",
    "cerrar",
    "reabrir",
]

TRANSICIONES_AVANCE: dict[tuple[EstadoTrimestreLiteral, AccionTrimestreLiteral], EstadoTrimestreLiteral] = {
    ("Aperturado", "iniciar_evaluacion"): "En Evaluación",
    ("En Evaluación", "cierre_preliminar"): "Cierre Preliminar",
    ("Cierre Preliminar", "cerrar"): "Cerrado",
}

MIN_LONGITUD_MOTIVO_REAPERTURA = 15
MIN_LONGITUD_DOCUMENTO_UGEL = 5

_ESTADO_BD_A_UI: dict[str, EstadoTrimestreLiteral] = {
    "aperturado": "Aperturado",
    "enEvaluacion": "En Evaluación",
    "cierrePreliminar": "Cierre Preliminar",
    "cerrado": "Cerrado",
}
_ESTADO_UI_A_BD: dict[str, str] = {etiqueta: bd for bd, etiqueta in _ESTADO_BD_A_UI.items()}

_NIVEL_BD_A_UI: dict[str, str] = {
    "primaria": "Primaria",
    "secundaria": "Secundaria",
}
_NIVEL_UI_A_BD: dict[str, str] = {etiqueta: bd for bd, etiqueta in _NIVEL_BD_A_UI.items()}

ROLES_PUBLICACION_LIBRETA: frozenset[str] = frozenset({"administrador", "direccion"})
_DOCENTE_LICENCIA_DEMO = "Prof. Miriam Huamaní Torres"


def _mapear_valor[T](mapa: dict[str, T], clave: str, descripcion: str) -> T:
    try:
        return mapa[clave]
    except KeyError as error:
        raise ValueError(f"{descripcion} desconocido: '{clave}'.") from error


def estado_bd_a_trimestre(estado_bd: str) -> EstadoTrimestreLiteral:
    """Convierte el valor físico de `enumEstadoTrimestre` en PostgreSQL a su etiqueta UI."""
    return _mapear_valor(_ESTADO_BD_A_UI, estado_bd, "Estado de trimestre en BD")


def estado_trimestre_a_bd(estado_etiqueta: str) -> str:
    """Convierte la etiqueta UI del trimestre al valor físico de `enumEstadoTrimestre`."""
    return _mapear_valor(_ESTADO_UI_A_BD, estado_etiqueta, "Estado de trimestre")


def nivel_bd_a_etiqueta(nivel_bd: str) -> str:
    """Convierte el valor físico de `enumNivelEducativo` en PostgreSQL a su etiqueta UI."""
    return _mapear_valor(_NIVEL_BD_A_UI, nivel_bd, "Nivel educativo en BD")


def nivel_a_bd(nivel_etiqueta: str) -> str:
    """Convierte la etiqueta UI del nivel educativo al valor físico de `enumNivelEducativo`."""
    return _mapear_valor(_NIVEL_UI_A_BD, nivel_etiqueta, "Nivel educativo")


def validar_permiso_transicion(rol: str, accion: AccionTrimestreLiteral | str) -> None:
    """Valida si el rol puede ejecutar la acción sobre el ciclo del trimestre (RF05, RF30, AC04)."""
    if rol == "administrador":
        return
    if rol == "direccion" and accion == "reabrir":
        return
    if rol == "direccion":
        raise PermisoInstitucionDenegadoError(
            "Dirección solo puede ejecutar la reapertura excepcional de un trimestre cerrado."
        )
    raise PermisoInstitucionDenegadoError(
        "Tu rol no tiene permiso para modificar el estado del trimestre."
    )


def validar_permiso_publicacion(rol: str) -> None:
    """Permite publicar libretas únicamente a Administrador y Dirección (RF27, AC04)."""
    if rol not in ROLES_PUBLICACION_LIBRETA:
        raise PermisoInstitucionDenegadoError(
            "Solo Administrador o Dirección pueden publicar la libreta del trimestre."
        )


def siguiente_hito_trimestre(
    estado_etiqueta: EstadoTrimestreLiteral | str,
    libreta_publicada: bool,
    numero: int,
) -> str:
    """Devuelve un texto descriptivo claro con el siguiente hito operativo del trimestre."""
    if estado_etiqueta == "Aperturado":
        return f"Trimestre {numero}: pendiente iniciar evaluación"
    if estado_etiqueta == "En Evaluación":
        return "Siguiente: Cierre Preliminar"
    if estado_etiqueta == "Cierre Preliminar":
        return "Siguiente: Cierre definitivo"
    return "Libreta publicada" if libreta_publicada else "Libreta por publicar"


def validar_transicion_trimestre(
    estado_actual: EstadoTrimestreLiteral,
    accion: AccionTrimestreLiteral,
    motivo: str | None = None,
    acta_emitida_siagie: bool = False,
    documento_ugel: str | None = None,
) -> tuple[EstadoTrimestreLiteral, bool]:
    """Valida una transición de estado de trimestre y devuelve (nuevo_estado, es_reapertura)."""
    if accion == "reabrir":
        if estado_actual != "Cerrado":
            raise TransicionTrimestreInvalidaError(
                f"Solo se puede reabrir un trimestre Cerrado (estado actual: {estado_actual})."
            )
        motivo_limpio = (motivo or "").strip()
        if len(motivo_limpio) < MIN_LONGITUD_MOTIVO_REAPERTURA:
            raise DatosReaperturaInvalidosError(
                "Describe el motivo de reapertura (mínimo 15 caracteres)."
            )
        if acta_emitida_siagie:
            doc_limpio = (documento_ugel or "").strip()
            if len(doc_limpio) < MIN_LONGITUD_DOCUMENTO_UGEL:
                raise DatosReaperturaInvalidosError(
                    "Registra el número de documento de autorización de la UGEL (mínimo 5 caracteres)."
                )
        return "Cierre Preliminar", True

    destino = TRANSICIONES_AVANCE.get((estado_actual, accion))
    if destino is None:
        raise TransicionTrimestreInvalidaError(
            f"La acción '{accion}' no es válida para un trimestre en estado '{estado_actual}'."
        )
    return destino, False


def validar_publicacion_libreta(
    estado_actual: EstadoTrimestreLiteral,
    libreta_publicada: bool,
) -> None:
    """Valida que un trimestre esté Cerrado y sin libreta publicada aún (RF27)."""
    if estado_actual != "Cerrado":
        raise TransicionTrimestreInvalidaError(
            f"No se puede publicar la libreta porque el trimestre está '{estado_actual}'."
        )
    if libreta_publicada:
        raise TransicionTrimestreInvalidaError(
            "La libreta de este trimestre ya fue publicada."
        )


LETRAS_SECCION_PERMITIDAS: tuple[str, ...] = tuple("ABCDEFGHIJKLMNOP")
MAX_GRADO_POR_NIVEL: dict[str, int] = {"Primaria": 6, "Secundaria": 5}


def validar_nueva_seccion(
    nivel: str,
    grado: int,
    letra: str,
    letras_existentes: list[str],
) -> str:
    """Valida nivel, grado y letra disponible (A–P) para crear una nueva sección (RF03)."""
    max_grado = MAX_GRADO_POR_NIVEL.get(nivel)
    if max_grado is None:
        raise DatosCatalogoInvalidosError(f"Nivel educativo no válido: '{nivel}'.")
    if grado < 1 or grado > max_grado:
        raise DatosCatalogoInvalidosError(
            f"El grado {grado} está fuera de rango para {nivel} (1 a {max_grado})."
        )
    letra_norm = letra.strip().upper()
    if letra_norm not in LETRAS_SECCION_PERMITIDAS:
        raise DatosCatalogoInvalidosError(
            f"La letra '{letra}' debe estar en el rango permitido A–P."
        )
    existentes_norm = {item.strip().upper() for item in letras_existentes}
    if letra_norm in existentes_norm:
        raise SeccionDuplicadaError(
            f"La sección {grado}.° {letra_norm} de {nivel} ya existe."
        )
    return letra_norm


def validar_eliminacion_seccion(cantidad_estudiantes: int) -> None:
    """Impide eliminar una sección mientras tenga estudiantes asignados (RF03)."""
    if cantidad_estudiantes > 0:
        raise SeccionConEstudiantesError(
            f"No se puede eliminar la sección: tiene {cantidad_estudiantes} estudiantes asignados. "
            "Muévelos a otra sección o quítalos primero."
        )


ANIO_LECTIVO_MINIMO = 2020
ANIO_LECTIVO_MAXIMO = 2100
NUMEROS_TRIMESTRE: tuple[int, ...] = (1, 2, 3)
NOMBRES_TRIMESTRE: dict[int, str] = {1: "I Trimestre", 2: "II Trimestre", 3: "III Trimestre"}


@dataclass(frozen=True)
class TrimestreNuevo:
    """Fechas de un trimestre al abrir el año lectivo o al corregirlas."""

    numero: int
    fecha_inicio: date
    fecha_fin: date


def _validar_fechas_trimestre(anio: int, trimestre: TrimestreNuevo) -> None:
    nombre = NOMBRES_TRIMESTRE.get(trimestre.numero, f"Trimestre {trimestre.numero}")
    if trimestre.fecha_fin <= trimestre.fecha_inicio:
        raise DatosCatalogoInvalidosError(
            f"{nombre}: la fecha de fin ({trimestre.fecha_fin.isoformat()}) debe ser posterior "
            f"a la de inicio ({trimestre.fecha_inicio.isoformat()})."
        )
    for fecha in (trimestre.fecha_inicio, trimestre.fecha_fin):
        if fecha.year != anio:
            raise DatosCatalogoInvalidosError(
                f"{nombre}: la fecha {fecha.isoformat()} está fuera del año lectivo {anio}."
            )


def _validar_orden_sin_solapamiento(ordenados: Sequence[TrimestreNuevo]) -> None:
    for anterior, siguiente in zip(ordenados, ordenados[1:], strict=False):
        if siguiente.fecha_inicio <= anterior.fecha_fin:
            raise DatosCatalogoInvalidosError(
                f"{NOMBRES_TRIMESTRE[siguiente.numero]}: debe empezar después del "
                f"{NOMBRES_TRIMESTRE[anterior.numero]} (termina el {anterior.fecha_fin.isoformat()})."
            )


def validar_trimestres_nuevos(anio: int, trimestres: Sequence[TrimestreNuevo]) -> tuple[TrimestreNuevo, ...]:
    """Valida las fechas de los tres trimestres de un año nuevo y los devuelve ordenados (RF05)."""
    if len(trimestres) != len(NUMEROS_TRIMESTRE):
        raise DatosCatalogoInvalidosError(
            f"El año lectivo debe tener exactamente tres trimestres (se recibieron {len(trimestres)})."
        )
    ordenados = tuple(sorted(trimestres, key=lambda trimestre: trimestre.numero))
    if tuple(trimestre.numero for trimestre in ordenados) != NUMEROS_TRIMESTRE:
        raise DatosCatalogoInvalidosError("Los trimestres deben numerarse 1, 2 y 3, sin repetirse.")
    for trimestre in ordenados:
        _validar_fechas_trimestre(anio, trimestre)
    _validar_orden_sin_solapamiento(ordenados)
    return ordenados


def validar_apertura_anio(
    anio_nuevo: int,
    anios_existentes: Collection[int],
    anio_vigente: int | None,
    estados_vigente: Sequence[str],
) -> None:
    """Valida que se pueda abrir el año: único, posterior y con el vigente cerrado (RF05)."""
    if not ANIO_LECTIVO_MINIMO <= anio_nuevo <= ANIO_LECTIVO_MAXIMO:
        raise DatosCatalogoInvalidosError(
            f"El año lectivo debe estar entre {ANIO_LECTIVO_MINIMO} y {ANIO_LECTIVO_MAXIMO}."
        )
    if anio_nuevo in anios_existentes:
        raise AnioLectivoDuplicadoError(f"El año lectivo {anio_nuevo} ya existe.")
    if anios_existentes and anio_nuevo < max(anios_existentes):
        raise DatosCatalogoInvalidosError(
            f"No se puede abrir el año {anio_nuevo}: es anterior al último año registrado ({max(anios_existentes)})."
        )
    if anio_vigente is not None and any(estado != "Cerrado" for estado in estados_vigente):
        raise TransicionTrimestreInvalidaError(
            f"Primero debes cerrar los tres trimestres del año vigente {anio_vigente}."
        )


def validar_edicion_fechas(
    anio: int,
    estado_etiqueta: str,
    trimestre: TrimestreNuevo,
    otros: Sequence[TrimestreNuevo],
) -> None:
    """Valida la corrección de fechas de un trimestre Aperturado sin solaparse con los otros (RF05)."""
    if estado_etiqueta != "Aperturado":
        raise TransicionTrimestreInvalidaError(
            f"Solo se pueden corregir las fechas de un trimestre Aperturado (estado actual: {estado_etiqueta})."
        )
    _validar_fechas_trimestre(anio, trimestre)
    todos = [otro for otro in otros if otro.numero != trimestre.numero] + [trimestre]
    _validar_orden_sin_solapamiento(sorted(todos, key=lambda item: item.numero))


def validar_desactivacion_area(nombre_area: str, secciones_con_asignacion: Sequence[str]) -> None:
    """Impide desactivar un área con docentes asignados en secciones del año vigente (RF03)."""
    if secciones_con_asignacion:
        raise AreaConAsignacionesError(
            f"No se puede desactivar {nombre_area}: tiene docentes asignados en "
            f"{', '.join(secciones_con_asignacion)}. Libera esas asignaciones primero."
        )


_ETIQUETA_CAMPO_PLANA: dict[str, str] = {
    "tutor": "Tutor(a)",
    "auxiliar": "Auxiliar",
    "titular": "Docente titular",
    "suplente": "Docente suplente",
}
_ETIQUETA_CARGO_PLANA: dict[str, str] = {
    "docente": "Docente",
    "auxiliar": "Auxiliar",
    "administrador": "Administrador",
    "direccion": "Dirección",
    "secretariaAcademica": "Secretaría Académica",
}


def validar_cargo(
    *,
    campo: str,
    cargo: str | None,
    permitido: str,
    permitir_vacio: bool = True,
) -> None:
    """Valida que el personal asignado tenga el cargo compatible con el puesto (RF03, RF04)."""
    etiqueta_campo = _ETIQUETA_CAMPO_PLANA.get(campo, campo)
    etiqueta_permitido = _ETIQUETA_CARGO_PLANA.get(permitido, permitido)
    cargo_limpio = (cargo or "").strip()
    if not cargo_limpio:
        if permitir_vacio:
            return
        raise DatosCatalogoInvalidosError(
            f"El campo {etiqueta_campo} requiere personal con cargo {etiqueta_permitido}."
        )
    if cargo_limpio != permitido:
        raise DatosCatalogoInvalidosError(
            f"El campo {etiqueta_campo} requiere personal con cargo {etiqueta_permitido}."
        )


def validar_titular_distinto_suplente(
    titular_id: str | None,
    suplente_id: str | None,
) -> None:
    """Impide asignar a la misma persona como titular y suplente en un curso (RF04)."""
    titular_limpio = (titular_id or "").strip()
    suplente_limpio = (suplente_id or "").strip()
    if titular_limpio and suplente_limpio and titular_limpio == suplente_limpio:
        raise DatosCatalogoInvalidosError(
            "El docente titular y el suplente deben ser distintos."
        )


def enmascarar_documento(documento: str | None) -> str:
    """Enmascara un documento dejando visibles los últimos 4 dígitos para distinguir homónimos."""
    limpio = (documento or "").strip()
    if not limpio:
        return ""
    if len(limpio) <= 4:
        return "*" * len(limpio)
    return f"{'*' * (len(limpio) - 4)}{limpio[-4:]}"


def calcular_alerta_seccion(
    *,
    tutor_estado: str | None = None,
    tutor_cargo: str | None = None,
    auxiliar_estado: str | None = None,
    auxiliar_cargo: str | None = None,
) -> str | None:
    """Calcula la alerta operativa de una sección priorizando personal bloqueado y cargo inválido."""
    if tutor_estado == "bloqueada":
        return "Tutor(a) bloqueado"
    if auxiliar_estado == "bloqueada":
        return "Auxiliar bloqueado"
    if (tutor_cargo and tutor_cargo != "docente") or (
        auxiliar_cargo and auxiliar_cargo != "auxiliar"
    ):
        return "Cargo no corresponde"
    return None


def calcular_alerta_asignacion(
    titular: str | None,
    suplente: str | None,
    *,
    titular_estado: str | None = None,
    suplente_estado: str | None = None,
    titular_cargo: str | None = None,
    suplente_cargo: str | None = None,
) -> str | None:
    """Calcula la alerta operativa para una asignación docente (RF04)."""
    if titular_estado == "bloqueada" or suplente_estado == "bloqueada":
        return "Docente bloqueado"
    if (titular_cargo and titular_cargo != "docente") or (
        suplente_cargo and suplente_cargo != "docente"
    ):
        return "Cargo no corresponde"
    titular_limpio = (titular or "").strip()
    suplente_limpio = (suplente or "").strip()
    if not titular_limpio and not suplente_limpio:
        return "Sin docente titular asignado"
    if not titular_limpio:
        return "Sin docente titular"
    # El directorio en BD entrega el nombre sin el prefijo "Prof.", que sí usan los datos de demostración.
    if titular_limpio.removeprefix("Prof. ") == _DOCENTE_LICENCIA_DEMO.removeprefix("Prof. ") and not suplente_limpio:
        return "Titular con licencia del 16 al 27 nov: asigna suplente"
    return None
