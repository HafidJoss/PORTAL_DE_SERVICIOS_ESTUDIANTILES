# Spec Delta

## ADDED Requirements

### Requirement: Apertura del año lectivo con tres trimestres (RF05, RF18, HU09, AC04)
El sistema SHALL permitir al `Administrador` abrir un año lectivo indicando el año y las fechas de inicio y fin de sus tres trimestres. El año queda vigente y sus trimestres en `Aperturado`. Solo puede existir un año vigente: abrir uno nuevo exige que todos los trimestres del vigente estén `Cerrado`, y entonces el anterior deja de ser vigente. Cada apertura se registra en auditoría.

#### Scenario: Apertura del primer año lectivo en una base sin año vigente (RF05, HU09)
- **GIVEN** no existe ningún año lectivo y el usuario autenticado tiene rol `Administrador`
- **WHEN** abre el año `2026` con el I Trimestre del `2026-03-02` al `2026-05-29`, el II del `2026-06-08` al `2026-09-11` y el III del `2026-09-21` al `2026-12-18`
- **THEN** el sistema responde `201` con el año `2026` vigente y sus tres trimestres numerados del 1 al 3 en estado `Aperturado`
- **AND** a partir de ese momento el tablero, los trimestres y las secciones dejan de responder que falta el año lectivo

#### Scenario: Auditoría de la apertura del año lectivo (RF18)
- **GIVEN** el `Administrador` abre el año `2026` con fechas válidas
- **WHEN** la apertura se confirma
- **THEN** la bitácora registra un evento de tipo `Estado` con fecha, hora, usuario, rol, IP, entidad `Año lectivo 2026` y cambio `—` → `Aperturado con 3 trimestres`

#### Scenario: Apertura de un año nuevo cuando el vigente está completamente cerrado (RF05)
- **GIVEN** el año `2026` es vigente y sus tres trimestres están en estado `Cerrado`
- **WHEN** el `Administrador` abre el año `2027` con fechas válidas
- **THEN** el año `2027` queda vigente con sus trimestres en `Aperturado` y el año `2026` deja de ser vigente sin perder sus trimestres, secciones ni registros

#### Scenario: Rechazo de un año nuevo mientras el vigente tiene trimestres sin cerrar (RF05)
- **GIVEN** el año `2026` es vigente y al menos uno de sus trimestres no está `Cerrado`
- **WHEN** el `Administrador` intenta abrir el año `2027`
- **THEN** el sistema responde `409` en formato Problem Details indicando que primero debe cerrar los trimestres del año vigente, y no crea ningún año ni registra auditoría

#### Scenario: Rechazo de un año duplicado o anterior al vigente (RF05)
- **GIVEN** el año `2026` ya existe
- **WHEN** el `Administrador` intenta abrir de nuevo el año `2026`, o un año anterior como `2025`
- **THEN** el sistema responde `409` para el año duplicado y `422` para el año anterior, en formato Problem Details y sin cambios

#### Scenario: Rechazo de fechas de trimestres inválidas (RF05)
- **GIVEN** el `Administrador` prepara la apertura del año `2026`
- **WHEN** envía un trimestre cuya fecha de fin es anterior o igual a su inicio, dos trimestres que se solapan o no siguen el orden I, II y III, una fecha fuera del año `2026`, o una cantidad de trimestres distinta de tres
- **THEN** el sistema responde `422` en formato Problem Details indicando el trimestre y la fecha inválida, sin crear el año

#### Scenario: Rechazo de la apertura para roles no autorizados (AC04)
- **GIVEN** un usuario autenticado con rol `Dirección`, `Secretaría Académica`, `Docente`, `Auxiliar`, `Apoderado` o `Estudiante`
- **WHEN** intenta abrir un año lectivo
- **THEN** el sistema responde `403` en formato Problem Details sin crear el año ni registrar auditoría

### Requirement: Corrección de fechas de un trimestre aperturado (RF05, RF18, HU09, AC04)
El sistema SHALL permitir al `Administrador` corregir las fechas de inicio y fin de un trimestre del año vigente mientras está en estado `Aperturado`, validando que no se solape con los otros trimestres ni salga del año, con control de concurrencia optimista y registro en auditoría.

#### Scenario: Corrección válida de fechas con auditoría (RF05, RF18)
- **GIVEN** el II Trimestre del año vigente está en `Aperturado` con fechas `2026-06-08` a `2026-09-11` y versión conocida
- **WHEN** el `Administrador` cambia su fin a `2026-09-18` enviando esa versión
- **THEN** el sistema guarda las fechas, incrementa la versión y registra en la bitácora un evento de tipo `Estado` con entidad `II Trimestre 2026` y cambio de `2026-06-08 – 2026-09-11` a `2026-06-08 – 2026-09-18`

#### Scenario: Rechazo de corrección en un trimestre que ya no está aperturado (RF05)
- **GIVEN** el I Trimestre está en `En Evaluación`, `Cierre Preliminar` o `Cerrado`
- **WHEN** el `Administrador` intenta corregir sus fechas
- **THEN** el sistema responde `409` en formato Problem Details sin modificar el trimestre

#### Scenario: Rechazo por solapamiento o conflicto de versión (RF05)
- **GIVEN** el II Trimestre está en `Aperturado`
- **WHEN** el `Administrador` envía fechas que se solapan con el I o el III Trimestre, o una versión distinta de la vigente
- **THEN** el sistema responde `422` por solapamiento o `409` por conflicto de versión, en formato Problem Details y sin cambios ni auditoría

#### Scenario: Rechazo de corrección para roles no autorizados (AC04)
- **GIVEN** un usuario autenticado con un rol distinto de `Administrador`
- **WHEN** intenta corregir las fechas de un trimestre
- **THEN** el sistema responde `403` en formato Problem Details sin modificar el trimestre

### Requirement: Respuesta explícita cuando no existe año lectivo vigente (RF05, AC04)
Cuando no exista un año lectivo vigente, las consultas y operaciones que dependen de él (tablero del Administrador, trimestres, secciones, asignaciones, estudiantes sin sección y nóminas) SHALL responder `404` en formato Problem Details con un tipo propio que identifique la ausencia del año lectivo, distinto del tipo genérico de recurso no encontrado.

#### Scenario: Consulta del tablero sin año vigente (RF05)
- **GIVEN** la base no tiene ningún año lectivo vigente y el usuario autenticado tiene rol `Administrador`
- **WHEN** consulta el tablero, los trimestres, las secciones de un grado o los estudiantes sin sección
- **THEN** cada consulta responde `404` con el tipo de problema `sin-anio-lectivo` y un detalle que indica que primero se debe abrir el año lectivo

#### Scenario: El tipo de problema no se confunde con otros recursos inexistentes (AC04)
- **GIVEN** existe un año lectivo vigente
- **WHEN** el `Administrador` consulta una sección con un identificador inexistente
- **THEN** el sistema responde `404` con el tipo genérico `no-encontrado` y no con `sin-anio-lectivo`

### Requirement: Activación y desactivación de áreas curriculares del catálogo (RF03, RF18, HU08, AC04)
El sistema SHALL permitir al `Administrador` desactivar un área curricular oficial que la institución no dicta y volver a activarla, sin borrarla del catálogo. Un área inactiva no se ofrece en la plana docente de las secciones. Cada cambio se registra en auditoría.

#### Scenario: Desactivación de un área sin asignaciones con auditoría (RF03, RF18)
- **GIVEN** el área `Inglés como lengua extranjera` de `Secundaria` está activa y no tiene docentes asignados en ninguna sección del año vigente
- **WHEN** el `Administrador` la desactiva
- **THEN** el catálogo la muestra como inactiva, deja de aparecer en la plana docente de las secciones de `Secundaria` y la bitácora registra un evento de tipo `Estado` con el cambio `Activa` → `Inactiva`

#### Scenario: Rechazo de desactivar un área con docentes asignados en el año vigente (RF03)
- **GIVEN** el área `Matemática` de `Secundaria` tiene un docente titular asignado en al menos una sección del año vigente
- **WHEN** el `Administrador` intenta desactivarla
- **THEN** el sistema responde `409` en formato Problem Details indicando las secciones que deben liberar la asignación primero, sin cambiar el área

#### Scenario: Reactivación de un área inactiva (RF03, RF18)
- **GIVEN** un área está inactiva
- **WHEN** el `Administrador` la activa
- **THEN** vuelve a ofrecerse en la plana docente de su nivel y la bitácora registra el cambio `Inactiva` → `Activa`

#### Scenario: Rechazo del cambio de estado de un área para roles no autorizados (AC04)
- **GIVEN** un usuario autenticado con un rol distinto de `Administrador`
- **WHEN** intenta activar o desactivar un área curricular
- **THEN** el sistema responde `403` en formato Problem Details sin modificar el catálogo

## MODIFIED Requirements

### Requirement: Catálogo oficial de asignaturas y competencias CNEB (RF03, HU08, AC04)
El sistema SHALL exponer al `Administrador` el catálogo oficial de asignaturas y competencias por nivel (`Primaria`, `Secundaria` y `Transversales`), mostrando las competencias numeradas (`C1`, `C2`, ...) y señalando que las transversales no pertenecen a un área curricular específica. El catálogo es un dato oficial del Currículo Nacional que el sistema provee ya cargado en todo entorno; el `Administrador` lo consulta y no puede crear, editar ni borrar asignaturas, competencias ni capacidades.

#### Scenario: Consulta del catálogo curricular filtrado por nivel
- **GIVEN** el Administrador accede a la pestaña `Asignaturas y competencias`
- **WHEN** alterna entre `Secundaria`, `Primaria` y `Transversales` y expande una asignatura
- **THEN** visualiza las asignaturas del nivel elegido con su conteo y listado completo de competencias oficiales

#### Scenario: Catálogo disponible en un entorno recién instalado (RF03)
- **GIVEN** un entorno cuya base de datos solo recibió las migraciones, sin ninguna semilla de desarrollo
- **WHEN** el `Administrador` consulta las asignaturas de `Primaria`, de `Secundaria` y las `Transversales`
- **THEN** cada nivel devuelve sus áreas curriculares oficiales con sus competencias y capacidades, y `Transversales` devuelve las competencias transversales sin área

#### Scenario: Cada asignatura informa si está activa (RF03)
- **GIVEN** el catálogo contiene áreas activas e inactivas
- **WHEN** el `Administrador` consulta las asignaturas de un nivel
- **THEN** cada asignatura indica si está activa, de modo que la interfaz pueda distinguir las que la institución no dicta

### Requirement: Asignación de docentes titulares y suplentes por sección y asignatura (RF03, RF18, HU08, AC04)
El sistema SHALL permitir al `Administrador` consultar y actualizar al docente titular y al suplente de cada asignatura en una sección, resaltando alertas de asignaturas sin titular o con titular con licencia sin suplente y registrando cada cambio en la bitácora de auditoría. Solo se listan y asignan las asignaturas activas del nivel de la sección.

#### Scenario: Actualización de docente suplente con alerta de licencia y registro en auditoría (RF03, RF18)
- **GIVEN** una asignatura en `2.° A` muestra alerta por docente titular con licencia sin suplente
- **WHEN** el Administrador selecciona un docente suplente
- **THEN** el sistema guarda la asignación, elimina la alerta y registra un evento de tipo `Asignación` en auditoría con los valores antes y después

#### Scenario: Rechazo de actualización de asignaciones para roles no autorizados (AC04)
- **GIVEN** un usuario autenticado con rol distinto a `Administrador`
- **WHEN** intenta consultar o modificar las asignaciones docentes del catálogo
- **THEN** el sistema responde con estado HTTP `403` en formato Problem Details sin alterar la plana docente

#### Scenario: La plana docente omite las áreas inactivas (RF03)
- **GIVEN** el área `Inglés como lengua extranjera` de `Secundaria` está inactiva
- **WHEN** el `Administrador` consulta la plana docente de una sección de `Secundaria` o intenta asignarle un titular en esa área
- **THEN** la consulta no lista el área y la asignación responde `422` en formato Problem Details indicando que el área está inactiva
