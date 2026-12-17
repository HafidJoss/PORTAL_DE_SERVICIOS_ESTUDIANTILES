# Spec Delta

## ADDED Requirements

### Requirement: Vínculo entre apoderado y estudiante (RF04, RF14, RF18, AC04)
El sistema SHALL permitir al `Administrador`, a `Dirección` y a `Secretaría Académica` vincular una cuenta de rol `Apoderado` con un estudiante que tenga ficha, indicando parentesco y si es el apoderado principal, y desvincularlos. Un estudiante puede tener varios apoderados y un apoderado varios estudiantes. Cada alta y baja se registra en auditoría.

#### Scenario: Vínculo exitoso y visible en la sesión del apoderado (RF04)
- **GIVEN** la cuenta `Apoderado` `Pedro Apoderado Uno` sin hijos vinculados y la estudiante `Ana Alumna Uno` con ficha registrada
- **WHEN** el `Administrador` vincula a Pedro con Ana como `Padre` y apoderado principal
- **THEN** el sistema responde `201`, la consulta de vínculos de Pedro lista a Ana con su parentesco, y en su siguiente consulta de sesión Pedro tiene a Ana en `hijos_vinculados`

#### Scenario: Auditoría del vínculo y la desvinculación (RF18)
- **GIVEN** un gestor autorizado vincula o desvincula a Pedro y Ana
- **WHEN** la operación se confirma
- **THEN** la bitácora registra un evento de tipo `Cuenta` con fecha, hora, usuario, rol, IP, entidad `Vínculo Pedro Apoderado Uno – Ana Alumna Uno` y cambio `—` → `Vinculado (Padre, principal)` o `Vinculado` → `Desvinculado`

#### Scenario: Desvinculación retira al menor de la sesión del apoderado (RF04, DA05)
- **GIVEN** Pedro está vinculado con Ana
- **WHEN** un gestor autorizado los desvincula
- **THEN** Pedro deja de ver a Ana en `hijos_vinculados` y cualquier consulta posterior de Pedro sobre los datos académicos de Ana responde `403`

#### Scenario: Un solo apoderado principal por estudiante (RF04)
- **GIVEN** Ana ya tiene a Pedro como apoderado principal
- **WHEN** un gestor vincula a otra cuenta `Apoderado` con Ana marcándola como principal
- **THEN** el nuevo vínculo queda como principal y el de Pedro deja de serlo, sin eliminarse

#### Scenario: Rechazo por vínculo duplicado, estudiante sin ficha o roles incorrectos (RF04)
- **GIVEN** Pedro ya está vinculado con Ana
- **WHEN** se intenta vincularlos otra vez, vincular a Pedro con una cuenta `Estudiante` que aún no tiene ficha, o usar como apoderado una cuenta que no es de rol `Apoderado`
- **THEN** el sistema responde `409` para el duplicado o el estudiante sin ficha (indicando que primero se registre su matrícula) y `422` para el rol incorrecto, en formato Problem Details y sin auditoría

#### Scenario: Rechazo de gestión de vínculos para roles no autorizados (AC04)
- **GIVEN** un usuario autenticado con rol `Docente`, `Auxiliar`, `Apoderado` o `Estudiante`
- **WHEN** intenta consultar, crear o eliminar un vínculo
- **THEN** el sistema responde `403` en formato Problem Details sin exponer ni modificar vínculos

### Requirement: Ficha del estudiante con código SIAGIE único (RF21, AC04)
El sistema SHALL mantener para cada cuenta de rol `Estudiante` a lo sumo una ficha con un código SIAGIE de 14 dígitos único en toda la institución. La ficha solo se crea al registrar la matrícula. Una vez creada, su código no cambia con este flujo.

#### Scenario: Código SIAGIE único en la institución (RF21)
- **GIVEN** un estudiante tiene la ficha con el código `05123487210201`
- **WHEN** se intenta crear otra ficha con ese código para otra cuenta `Estudiante`
- **THEN** la operación se rechaza con `409` en formato Problem Details y no se crea la segunda ficha

#### Scenario: La ficha aparece en el listado de cuentas (RF21)
- **GIVEN** una cuenta `Estudiante` con ficha y matrícula vigente sin sección
- **WHEN** un gestor lista las cuentas en `Cuentas y roles`
- **THEN** la cuenta muestra su código SIAGIE y, en su detalle escolar, `Sin sección · 1.° de Secundaria`
