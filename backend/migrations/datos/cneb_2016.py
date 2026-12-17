"""Catálogo oficial del Currículo Nacional de la Educación Básica (CNEB 2016, MINEDU) para EBR.

Fuente de datos de la migración `0004_datos_catalogo_cneb`. Cada competencia usa como código `C<n>`,
donde `n` es su número oficial en el CNEB (1 a 31). Las competencias 28 y 29 son transversales.

Alcance: áreas de Educación Básica Regular de primaria y secundaria en castellano. Se omiten
«Castellano como segunda lengua» (C10–C12) y la lengua originaria, propias de la EIB.

Pendiente: verificación del usuario contra el documento oficial del MINEDU (tarea 1.2 del cambio
`institucion-apertura-anio-y-catalogo-cneb`). Una corrección posterior entra con una migración nueva.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class CompetenciaCneb:
    codigo: str
    nombre: str
    capacidades: tuple[str, ...]


@dataclass(frozen=True)
class AreaCneb:
    nombre: str
    nivel: str
    competencias: tuple[CompetenciaCneb, ...]


# --- Competencias (número oficial del CNEB) ---------------------------------------------------

C1 = CompetenciaCneb(
    "C1",
    "Construye su identidad",
    (
        "Se valora a sí mismo",
        "Autorregula sus emociones",
        "Reflexiona y argumenta éticamente",
        "Vive su sexualidad de manera integral y responsable de acuerdo a su etapa de desarrollo y madurez",
    ),
)
C2 = CompetenciaCneb(
    "C2",
    "Se desenvuelve de manera autónoma a través de su motricidad",
    ("Comprende su cuerpo", "Se expresa corporalmente"),
)
C3 = CompetenciaCneb(
    "C3",
    "Asume una vida saludable",
    (
        "Comprende las relaciones entre la actividad física, alimentación, postura e higiene personal "
        "y del ambiente, y la salud",
        "Incorpora prácticas que mejoran su calidad de vida",
    ),
)
C4 = CompetenciaCneb(
    "C4",
    "Interactúa a través de sus habilidades sociomotrices",
    ("Se relaciona utilizando sus habilidades sociomotrices", "Crea y aplica estrategias y tácticas de juego"),
)
C5 = CompetenciaCneb(
    "C5",
    "Aprecia de manera crítica manifestaciones artístico-culturales",
    (
        "Percibe manifestaciones artístico-culturales",
        "Contextualiza manifestaciones artístico-culturales",
        "Reflexiona creativa y críticamente sobre manifestaciones artístico-culturales",
    ),
)
C6 = CompetenciaCneb(
    "C6",
    "Crea proyectos desde los lenguajes artísticos",
    (
        "Explora y experimenta los lenguajes artísticos",
        "Aplica procesos creativos",
        "Evalúa y comunica sus procesos y proyectos",
    ),
)

_CAPACIDADES_ORAL = (
    "Obtiene información del texto oral",
    "Infiere e interpreta información del texto oral",
    "Adecúa, organiza y desarrolla las ideas de forma coherente y cohesionada",
    "Utiliza recursos no verbales y paraverbales de forma estratégica",
    "Interactúa estratégicamente con distintos interlocutores",
    "Reflexiona y evalúa la forma, el contenido y contexto del texto oral",
)
_CAPACIDADES_LECTURA = (
    "Obtiene información del texto escrito",
    "Infiere e interpreta información del texto",
    "Reflexiona y evalúa la forma, el contenido y contexto del texto",
)
_CAPACIDADES_ESCRITURA = (
    "Adecúa el texto a la situación comunicativa",
    "Organiza y desarrolla las ideas de forma coherente y cohesionada",
    "Utiliza convenciones del lenguaje escrito de forma pertinente",
    "Reflexiona y evalúa la forma, el contenido y contexto del texto escrito",
)

C7 = CompetenciaCneb("C7", "Se comunica oralmente en su lengua materna", _CAPACIDADES_ORAL)
C8 = CompetenciaCneb("C8", "Lee diversos tipos de textos escritos en su lengua materna", _CAPACIDADES_LECTURA)
C9 = CompetenciaCneb("C9", "Escribe diversos tipos de textos en su lengua materna", _CAPACIDADES_ESCRITURA)
C13 = CompetenciaCneb("C13", "Se comunica oralmente en inglés como lengua extranjera", _CAPACIDADES_ORAL)
C14 = CompetenciaCneb(
    "C14", "Lee diversos tipos de textos escritos en inglés como lengua extranjera", _CAPACIDADES_LECTURA
)
C15 = CompetenciaCneb(
    "C15", "Escribe diversos tipos de textos en inglés como lengua extranjera", _CAPACIDADES_ESCRITURA
)

C16 = CompetenciaCneb(
    "C16",
    "Convive y participa democráticamente en la búsqueda del bien común",
    (
        "Interactúa con todas las personas",
        "Construye normas y asume acuerdos y leyes",
        "Maneja conflictos de manera constructiva",
        "Delibera sobre asuntos públicos",
        "Participa en acciones que promueven el bienestar común",
    ),
)
C17 = CompetenciaCneb(
    "C17",
    "Construye interpretaciones históricas",
    (
        "Interpreta críticamente fuentes diversas",
        "Comprende el tiempo histórico",
        "Elabora explicaciones sobre procesos históricos",
    ),
)
C18 = CompetenciaCneb(
    "C18",
    "Gestiona responsablemente el espacio y el ambiente",
    (
        "Comprende las relaciones entre los elementos naturales y sociales",
        "Maneja fuentes de información para comprender el espacio geográfico y el ambiente",
        "Genera acciones para conservar el ambiente local y global",
    ),
)
C19 = CompetenciaCneb(
    "C19",
    "Gestiona responsablemente los recursos económicos",
    (
        "Comprende las relaciones entre los elementos del sistema económico y financiero",
        "Toma decisiones económicas y financieras",
    ),
)
C20 = CompetenciaCneb(
    "C20",
    "Indaga mediante métodos científicos para construir sus conocimientos",
    (
        "Problematiza situaciones para hacer indagación",
        "Diseña estrategias para hacer indagación",
        "Genera y registra datos o información",
        "Analiza datos e información",
        "Evalúa y comunica el proceso y resultados de su indagación",
    ),
)
C21 = CompetenciaCneb(
    "C21",
    "Explica el mundo físico basándose en conocimientos sobre los seres vivos, materia y energía, "
    "biodiversidad, Tierra y universo",
    (
        "Comprende y usa conocimientos sobre los seres vivos, materia y energía, biodiversidad, Tierra y universo",
        "Evalúa las implicancias del saber y del quehacer científico y tecnológico",
    ),
)
C22 = CompetenciaCneb(
    "C22",
    "Diseña y construye soluciones tecnológicas para resolver problemas de su entorno",
    (
        "Determina una alternativa de solución tecnológica",
        "Diseña la alternativa de solución tecnológica",
        "Implementa y valida la alternativa de solución tecnológica",
        "Evalúa y comunica el funcionamiento y los impactos de su alternativa de solución tecnológica",
    ),
)
C23 = CompetenciaCneb(
    "C23",
    "Resuelve problemas de cantidad",
    (
        "Traduce cantidades a expresiones numéricas",
        "Comunica su comprensión sobre los números y las operaciones",
        "Usa estrategias y procedimientos de estimación y cálculo",
        "Argumenta afirmaciones sobre las relaciones numéricas y las operaciones",
    ),
)
C24 = CompetenciaCneb(
    "C24",
    "Resuelve problemas de regularidad, equivalencia y cambio",
    (
        "Traduce datos y condiciones a expresiones algebraicas y gráficas",
        "Comunica su comprensión sobre las relaciones algebraicas",
        "Usa estrategias y procedimientos para encontrar equivalencias y reglas generales",
        "Argumenta afirmaciones sobre relaciones de cambio y equivalencia",
    ),
)
C25 = CompetenciaCneb(
    "C25",
    "Resuelve problemas de forma, movimiento y localización",
    (
        "Modela objetos con formas geométricas y sus transformaciones",
        "Comunica su comprensión sobre las formas y relaciones geométricas",
        "Usa estrategias y procedimientos para orientarse en el espacio",
        "Argumenta afirmaciones sobre relaciones geométricas",
    ),
)
C26 = CompetenciaCneb(
    "C26",
    "Resuelve problemas de gestión de datos e incertidumbre",
    (
        "Representa datos con gráficos y medidas estadísticas o probabilísticas",
        "Comunica su comprensión de los conceptos estadísticos y probabilísticos",
        "Usa estrategias y procedimientos para recopilar y procesar datos",
        "Sustenta conclusiones o decisiones con base en la información obtenida",
    ),
)
C27 = CompetenciaCneb(
    "C27",
    "Gestiona proyectos de emprendimiento económico o social",
    (
        "Crea propuestas de valor",
        "Aplica habilidades técnicas",
        "Trabaja cooperativamente para lograr objetivos y metas",
        "Evalúa los resultados del proyecto de emprendimiento",
    ),
)
C30 = CompetenciaCneb(
    "C30",
    "Construye su identidad como persona humana, amada por Dios, digna, libre y trascendente, "
    "comprendiendo la doctrina de su propia religión, abierto al diálogo con las que le son cercanas",
    (
        "Conoce a Dios y asume su identidad religiosa y espiritual como persona digna, libre y trascendente",
        "Cultiva y valora las manifestaciones religiosas de su entorno argumentando su fe de manera "
        "comprensible y respetuosa",
    ),
)
C31 = CompetenciaCneb(
    "C31",
    "Asume la experiencia del encuentro personal y comunitario con Dios en su proyecto de vida "
    "en coherencia con su creencia religiosa",
    (
        "Transforma su entorno desde el encuentro personal y comunitario con Dios y desde la fe que profesa",
        "Actúa coherentemente en razón de su fe según los principios de su conciencia moral en situaciones "
        "concretas de la vida",
    ),
)

# --- Competencias transversales (sin área) -----------------------------------------------------

COMPETENCIAS_TRANSVERSALES: tuple[CompetenciaCneb, ...] = (
    CompetenciaCneb(
        "C28",
        "Se desenvuelve en entornos virtuales generados por las TIC",
        (
            "Personaliza entornos virtuales",
            "Gestiona información del entorno virtual",
            "Interactúa en entornos virtuales",
            "Crea objetos virtuales en diversos formatos",
        ),
    ),
    CompetenciaCneb(
        "C29",
        "Gestiona su aprendizaje de manera autónoma",
        (
            "Define metas de aprendizaje",
            "Organiza acciones estratégicas para alcanzar sus metas de aprendizaje",
            "Monitorea y ajusta su desempeño durante el proceso de aprendizaje",
        ),
    ),
)

# --- Áreas curriculares por nivel, en el orden del plan de estudios ----------------------------

AREAS_CNEB: tuple[AreaCneb, ...] = (
    AreaCneb("Matemática", "primaria", (C23, C24, C25, C26)),
    AreaCneb("Comunicación", "primaria", (C7, C8, C9)),
    AreaCneb("Personal Social", "primaria", (C1, C16, C17, C18, C19)),
    AreaCneb("Arte y Cultura", "primaria", (C5, C6)),
    AreaCneb("Ciencia y Tecnología", "primaria", (C20, C21, C22)),
    AreaCneb("Educación Física", "primaria", (C2, C3, C4)),
    AreaCneb("Educación Religiosa", "primaria", (C30, C31)),
    AreaCneb("Matemática", "secundaria", (C23, C24, C25, C26)),
    AreaCneb("Comunicación", "secundaria", (C7, C8, C9)),
    AreaCneb("Inglés como lengua extranjera", "secundaria", (C13, C14, C15)),
    AreaCneb("Arte y Cultura", "secundaria", (C5, C6)),
    AreaCneb("Ciencias Sociales", "secundaria", (C17, C18, C19)),
    AreaCneb("Desarrollo Personal, Ciudadanía y Cívica", "secundaria", (C1, C16)),
    AreaCneb("Educación Física", "secundaria", (C2, C3, C4)),
    AreaCneb("Educación Religiosa", "secundaria", (C30, C31)),
    AreaCneb("Ciencia y Tecnología", "secundaria", (C20, C21, C22)),
    AreaCneb("Educación para el Trabajo", "secundaria", (C27,)),
)
