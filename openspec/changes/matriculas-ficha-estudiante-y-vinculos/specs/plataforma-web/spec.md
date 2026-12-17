# Spec Delta

## ADDED Requirements

### Requirement: Contratos OpenAPI de matrícula del año y vínculos de apoderado (RC03, AC06)
La API SHALL declarar en su esquema OpenAPI, con validación de entrada y respuestas Problem Details, las operaciones para registrar la matrícula del año de un estudiante, listar los estudiantes sin matrícula y consultar, crear y eliminar los vínculos de una cuenta de apoderado.

#### Scenario: Esquema OpenAPI declara las nuevas operaciones (RC03, AC06)
- **GIVEN** la API expone su esquema OpenAPI vigente
- **WHEN** se inspeccionan las rutas bajo `/api/v1/matriculas/` y `/api/v1/personas/`
- **THEN** están declaradas:
  - `POST /api/v1/matriculas/matriculas`;
  - `GET /api/v1/matriculas/sin-matricula`;
  - `GET`, `POST` y `DELETE /api/v1/personas/cuentas/{cuenta_id}/vinculos`.

  Cada una con sus esquemas de entrada y salida y respuestas `403`, `404`, `409` y `422` en formato Problem Details.

### Requirement: Matrícula y vínculos desde Cuentas y roles (RC01, AC07)
El Portal de Administración SHALL ofrecer en `Cuentas y roles` la acción `Matricular` para las cuentas `Estudiante` sin matrícula del año vigente y la acción `Hijos vinculados` para las cuentas `Apoderado`, y el panel `Sin sección` SHALL mostrar cuántos estudiantes aún no tienen matrícula con un acceso a esa lista.

#### Scenario: Matricular desde Cuentas lleva al estudiante a Sin sección (AC07)
- **GIVEN** un Administrador en `/cuentas` ve una cuenta `Estudiante` marcada `Sin matrícula 2026`
- **WHEN** usa `Matricular`, ingresa código SIAGIE, nivel y grado válidos y confirma
- **THEN** la cuenta deja de mostrar `Sin matrícula 2026` y el estudiante aparece en el panel `Sin sección` del catálogo

#### Scenario: Errores de matrícula se muestran en el formulario (AC07)
- **GIVEN** el formulario `Matricular` abierto
- **WHEN** la API responde `409` porque el código SIAGIE ya pertenece a otro estudiante
- **THEN** el formulario conserva los datos y muestra el detalle junto al campo del código

#### Scenario: Gestión de hijos vinculados de un apoderado (AC07)
- **GIVEN** un gestor en `/cuentas` abre `Hijos vinculados` de una cuenta `Apoderado`
- **WHEN** busca un estudiante con ficha, lo agrega con parentesco y luego lo quita
- **THEN** la lista de hijos se actualiza tras cada operación, y los estudiantes sin ficha aparecen deshabilitados con la indicación `Primero registra su matrícula`

#### Scenario: Contador de estudiantes sin matrícula en Sin sección (AC07)
- **GIVEN** hay dos cuentas `Estudiante` sin matrícula del año vigente
- **WHEN** el Administrador abre el panel `Sin sección` del catálogo
- **THEN** el panel muestra `2 estudiantes sin matrícula` con un enlace a `/cuentas` filtrado por esos estudiantes
