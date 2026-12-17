# Spec Delta

## ADDED Requirements

### Requirement: Registro de la matrícula del año de un estudiante (RF21, RF18, HU13, AC04)
El sistema SHALL permitir al `Administrador` y a `Secretaría Académica` registrar la matrícula del año lectivo vigente de una cuenta de rol `Estudiante`, indicando código SIAGIE de 14 dígitos, nivel y grado. Si el estudiante no tiene ficha, se crea con ese código. La matrícula nace sin sección y en estado `Activo`, y se registra en auditoría.

#### Scenario: Matrícula de un estudiante creado desde Cuentas (RF21, HU13)
- **GIVEN** existe el año lectivo vigente `2026` y una cuenta de rol `Estudiante` `Ana Alumna Uno` sin ficha ni matrícula
- **WHEN** el `Administrador` registra su matrícula con código SIAGIE `05123487210301`, nivel `Secundaria` y grado `1`
- **THEN** el sistema responde `201`, el estudiante aparece en el pool `Sin sección` como `1.°` de `Secundaria` con ese código y deja de figurar entre los estudiantes sin matrícula
- **AND** a partir de ahí puede asignarse a una sección de `1.°` de `Secundaria` con la operación de asignación existente

#### Scenario: Auditoría del registro de matrícula (RF18)
- **GIVEN** un usuario de `Secretaría Académica` registra la matrícula de `Ana Alumna Uno`
- **WHEN** la operación se confirma
- **THEN** la bitácora registra un evento de tipo `Asignación` con fecha, hora, usuario, rol `Secretaría Académica`, IP, entidad `Ana Alumna Uno` y cambio `Sin matrícula` → `Matriculada en 1.° de Secundaria 2026`

#### Scenario: Matrícula de un estudiante que ya tiene ficha (RF21)
- **GIVEN** un estudiante con ficha y código SIAGIE registrados en un año anterior y sin matrícula en el año vigente
- **WHEN** el `Administrador` registra su matrícula del año vigente indicando el mismo código, nivel y grado
- **THEN** el sistema conserva la ficha existente y crea solo la matrícula del año vigente

#### Scenario: Rechazo por código SIAGIE inválido o ya usado por otro estudiante (RF21)
- **GIVEN** el código `05123487210201` pertenece a otro estudiante
- **WHEN** el `Administrador` intenta matricular a `Ana Alumna Uno` con ese código, con un código que no tiene exactamente 14 dígitos, o con un código distinto al de la ficha que ya tiene
- **THEN** el sistema responde `409` para el código de otro estudiante o distinto al de su ficha, y `422` para el formato inválido, en formato Problem Details y sin crear ficha ni matrícula

#### Scenario: Rechazo por matrícula repetida, grado fuera de rango o cuenta que no es de estudiante (RF21)
- **GIVEN** el año lectivo vigente `2026`
- **WHEN** se intenta matricular a un estudiante que ya tiene matrícula en `2026`, con grado `6` de `Secundaria` o `7` de `Primaria`, o sobre una cuenta de rol `Apoderado`
- **THEN** el sistema responde `409` para la matrícula repetida y `422` para el grado fuera de rango o la cuenta de otro rol, en formato Problem Details y sin cambios

#### Scenario: Rechazo sin año lectivo vigente (RF21)
- **GIVEN** no existe un año lectivo vigente
- **WHEN** el `Administrador` intenta registrar una matrícula
- **THEN** el sistema responde `404` con el tipo de problema `sin-anio-lectivo`

#### Scenario: Rechazo del registro de matrícula para roles no autorizados (AC04)
- **GIVEN** un usuario autenticado con rol `Dirección`, `Docente`, `Auxiliar`, `Apoderado` o `Estudiante`
- **WHEN** intenta registrar una matrícula
- **THEN** el sistema responde `403` en formato Problem Details sin crear ficha, matrícula ni auditoría

### Requirement: Consulta de estudiantes sin matrícula en el año vigente (RF21, HU13, AC04)
El sistema SHALL permitir al `Administrador` y a `Secretaría Académica` listar las cuentas de rol `Estudiante` que no tienen matrícula en el año lectivo vigente, con su nombre, DNI y código SIAGIE si ya tienen ficha, ordenadas alfabéticamente, para completar su matrícula.

#### Scenario: Listado de estudiantes pendientes de matrícula (RF21)
- **GIVEN** el año vigente `2026`, dos cuentas `Estudiante` sin matrícula (una sin ficha y otra con ficha de un año anterior) y una tercera ya matriculada
- **WHEN** el `Administrador` consulta los estudiantes sin matrícula
- **THEN** la respuesta incluye solo las dos primeras, en orden alfabético, con su DNI, y muestra el código SIAGIE solo en la que tiene ficha

#### Scenario: Rechazo de la consulta para roles no autorizados o sin año vigente (AC04)
- **GIVEN** un usuario con rol `Dirección`, `Docente`, `Auxiliar`, `Apoderado` o `Estudiante`, o un entorno sin año lectivo vigente
- **WHEN** consulta los estudiantes sin matrícula
- **THEN** el sistema responde `403` para el rol no autorizado y `404` con el tipo `sin-anio-lectivo` cuando falta el año, en formato Problem Details
