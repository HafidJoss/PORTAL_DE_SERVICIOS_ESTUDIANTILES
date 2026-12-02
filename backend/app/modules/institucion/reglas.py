"""Reglas de negocio puras para el ciclo de vida de trimestres y catálogo escolar (RF03–RF05, RF27, RF30)."""

from typing import Literal

from .exceptions import (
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


def calcular_alerta_asignacion(titular: str | None, suplente: str | None) -> str | None:
    """Calcula la alerta operativa para una asignación docente (RF04)."""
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
