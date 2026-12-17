# Spec Delta

## ADDED Requirements

### Requirement: Contratos OpenAPI de apertura del año lectivo y estado de áreas (RC03, AC06)
La API SHALL declarar en su esquema OpenAPI, con validación de entrada y respuestas Problem Details, las operaciones para abrir un año lectivo con sus tres trimestres, corregir las fechas de un trimestre y activar o desactivar un área curricular, además del tipo de problema que indica la ausencia de año lectivo vigente.

#### Scenario: Esquema OpenAPI declara las nuevas operaciones de institucion (RC03, AC06)
- **GIVEN** la API expone su esquema OpenAPI vigente
- **WHEN** se inspeccionan las rutas registradas bajo `/api/v1/institucion/`
- **THEN** están declaradas `POST /api/v1/institucion/anios-lectivos`, `PATCH /api/v1/institucion/trimestres/{trimestre_id}/fechas` y `PATCH /api/v1/institucion/asignaturas/{asignatura_id}/activa`, con sus esquemas de entrada y salida y respuestas `403`, `404`, `409` y `422` en formato Problem Details

#### Scenario: Asignaturas del catálogo exponen identificador y estado activo (RC03)
- **GIVEN** la API expone el esquema de salida del catálogo de asignaturas
- **WHEN** se inspecciona cada asignatura del catálogo
- **THEN** incluye su identificador y si está activa, además de su nombre, nivel y competencias

### Requirement: Estado vacío guiado en el Portal de Administración sin año lectivo (RC01, AC07)
Cuando la API indique que no existe un año lectivo vigente, el Portal de Administración SHALL mostrar en `Inicio`, `Año y trimestres` y `Catálogo escolar → Secciones` un estado vacío que explique la situación y lleve al formulario de apertura, en lugar de un mensaje de error genérico.

#### Scenario: Administrador sin año vigente ve el formulario de apertura (AC07)
- **GIVEN** un Administrador autenticado en un entorno sin año lectivo vigente
- **WHEN** navega a `/trimestres`
- **THEN** la vista muestra el formulario `Abrir año lectivo` con el año sugerido y las fechas de los tres trimestres, y al confirmarlo con datos válidos muestra los trimestres en `Aperturado`

#### Scenario: Inicio y Secciones enlazan a la apertura del año (AC07)
- **GIVEN** un Administrador autenticado en un entorno sin año lectivo vigente
- **WHEN** abre `/inicio` o la pestaña `Secciones` de `/catalogo`
- **THEN** cada vista muestra un aviso que indica que primero debe abrirse el año lectivo y un enlace a `/trimestres`, sin mostrar indicadores vacíos ni errores técnicos

#### Scenario: Errores de validación de la apertura se muestran por campo (AC07)
- **GIVEN** el Administrador completa el formulario `Abrir año lectivo`
- **WHEN** la API responde `422` porque un trimestre se solapa con otro o una fecha está fuera del año
- **THEN** el formulario conserva los datos ingresados y señala el trimestre y la fecha con el detalle devuelto por la API

### Requirement: Edición de fechas y activación de áreas en el Portal de Administración (RC01, AC07)
El Portal de Administración SHALL permitir editar las fechas de un trimestre en `Aperturado` desde `Año y trimestres` y activar o desactivar áreas desde `Catálogo escolar → Asignaturas y competencias`, mostrando el estado actual y el resultado de cada operación.

#### Scenario: Edición de fechas disponible solo para trimestres aperturados (AC07)
- **GIVEN** el año vigente tiene un trimestre en `Aperturado` y otro en `En Evaluación`
- **WHEN** el Administrador revisa la tarjeta de cada trimestre en `/trimestres`
- **THEN** solo el trimestre `Aperturado` ofrece la acción `Editar fechas`, y al guardar fechas válidas la tarjeta muestra las nuevas fechas

#### Scenario: Interruptor de área activa en el catálogo (AC07)
- **GIVEN** el Administrador consulta las asignaturas de `Secundaria`
- **WHEN** desactiva un área sin docentes asignados
- **THEN** el área queda marcada como inactiva en la lista, y si la API responde `409` porque el área tiene docentes asignados, la vista muestra el detalle y mantiene el área activa
