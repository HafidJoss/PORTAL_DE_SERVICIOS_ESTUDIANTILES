## ADDED Requirements

### Requirement: Persistencia de nómina vigente y permisos de Secretaría Académica (RF21, RF18, AC04)
El sistema SHALL persistir en base de datos las matrículas del año lectivo vigente (diferenciando el pool sin sección asignada de la nómina por sección) y permitir tanto a `Secretaría Académica` como al `Administrador` consultar el pool, asignar por grado, mover o retirar al pool y cambiar el estado escolar registrando cada mutación en auditoría.

#### Scenario: Secretaría Académica asigna y mueve estudiantes con persistencia y auditoría (RF21, RF18)
- **GIVEN** un usuario autenticado con rol `Secretaría Académica`, un estudiante en el pool sin sección de `1.°` de `Secundaria` y una sección `1.° P` del mismo grado y nivel
- **WHEN** asigna el estudiante a `1.° P`, luego lo mueve a otra sección de `1.°` o cambia su estado a `Trasladado`
- **THEN** la nómina y el pool persisten actualizados en base de datos y cada cambio queda registrado en auditoría con el usuario y rol de `Secretaría Académica`

#### Scenario: Rechazo de acceso a operaciones de matrícula para roles no autorizados (AC04)
- **GIVEN** un usuario autenticado con rol `Dirección`, `Docente`, `Auxiliar`, `Apoderado` o `Estudiante`
- **WHEN** intenta consultar el pool sin sección, listar la nómina administrativa o modificar una matrícula
- **THEN** el sistema deniega la operación con estado HTTP `403` en formato Problem Details sin exponer ni alterar registros

### Requirement: Enriquecimiento del perfil de sesión con grado, sección y tutor vigentes (RF01, RF04, RF21)
El sistema SHALL enriquecer el perfil de sesión autenticado y el resumen administrativo de cuentas de estudiantes con los datos escolares vigentes del año lectivo: `grado_seccion` y `tutor` para `Estudiante` y cada hijo de `Apoderado`, `secciones_a_cargo` para `Docente` (como titular, suplente o tutor) y el detalle `extra` de matrícula del estudiante.

#### Scenario: Sesión de estudiante y apoderado incluye grado, sección y tutor vigentes (RF01, RF21)
- **GIVEN** un estudiante con matrícula activa en `3.° B` cuyo tutor es `Julio Gamboa Rojas` y un apoderado vinculado a ese estudiante
- **WHEN** cada uno consulta su perfil de sesión autenticado
- **THEN** el perfil del estudiante incluye `grado_seccion = "3.° B"` y `tutor` vigente, y el perfil del apoderado incluye los mismos datos en `hijos_vinculados`

#### Scenario: Sesión de docente y listado administrativo reflejan carga y matrícula vigentes (RF04, RF21)
- **GIVEN** un docente asignado como titular, suplente o tutor en secciones del año lectivo vigente y un estudiante matriculado en `1.° A`
- **WHEN** el docente consulta su sesión y un gestor lista cuentas en `personas`
- **THEN** la sesión del docente expone `secciones_a_cargo` con sus secciones vigentes y la ficha del estudiante muestra su sección vigente en `extra`
