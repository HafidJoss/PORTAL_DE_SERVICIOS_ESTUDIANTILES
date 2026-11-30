## ADDED Requirements

### Requirement: Persistencia relacional del catálogo escolar, trimestres y solicitudes operativas (RF03, RF04, RF05, RF18, ADR-008)
El sistema SHALL persistir en base de datos el año lectivo vigente, sus trimestres con control de concurrencia optimista, las secciones escolares (`A–P`), el catálogo de asignaturas y competencias CNEB, las asignaciones de docentes titulares y suplentes y las solicitudes operativas, registrando cada mutación en auditoría dentro de la misma transacción.

#### Scenario: Persistencia de secciones, asignaciones docentes y solicitudes operativas (RF03, RF04, RF31)
- **GIVEN** un usuario autenticado con rol `Administrador` gestiona secciones, asignaciones docentes o la bandeja de solicitudes
- **WHEN** crea una sección en letra libre, actualiza un tutor, asigna un docente suplente o marca una solicitud como atendida
- **THEN** los cambios persisten entre peticiones, reflejan el conteo real de estudiantes de la sección y registran los eventos de tipo `Asignación` en auditoría con usuario real e IP

#### Scenario: Conflicto por actualización concurrente de un trimestre (RF05)
- **GIVEN** un trimestre tiene una versión vigente conocida y otro proceso actualiza previamente su estado incrementando dicha versión
- **WHEN** el `Administrador` envía una transición usando la versión anterior o en conflicto concurrente
- **THEN** el sistema rechaza la operación con estado HTTP `409` en formato Problem Details sin sobrescribir el estado ni registrar auditoría

#### Scenario: Bloqueo de eliminación de sección con estudiantes matriculados (RF03, ADR-008)
- **GIVEN** una sección persistida tiene al menos un estudiante matriculado
- **WHEN** el `Administrador` solicita eliminarla
- **THEN** el sistema consulta la ocupación vigente sin acoplamiento cíclico y rechaza la eliminación con estado HTTP `409` en formato Problem Details

### Requirement: Permisos de Dirección para publicación de libretas y reapertura excepcional (RF27, RF30, RF18, AC04)
El sistema SHALL permitir tanto a `Dirección` como al `Administrador` publicar la libreta de un trimestre `Cerrado` y ejecutar su reapertura excepcional con motivo obligatorio (y documento UGEL tras el Acta Oficial), manteniendo las transiciones regulares de trimestre exclusivas del `Administrador`.

#### Scenario: Dirección publica la libreta de un trimestre cerrado con auditoría (RF27, RF18)
- **GIVEN** un usuario autenticado con rol `Dirección` y un trimestre en estado `Cerrado` con su libreta pendiente de publicación
- **WHEN** confirma `Publicar libreta`
- **THEN** el sistema marca la libreta como publicada con su fecha y registra en la bitácora un evento `Libreta` (`No publicada` → `Publicada`) atribuido al usuario de `Dirección` y su IP

#### Scenario: Dirección reabre excepcionalmente un trimestre cerrado con motivo y autorización UGEL (RF30, RF18)
- **GIVEN** un usuario autenticado con rol `Dirección` y un trimestre en estado `Cerrado`
- **WHEN** ejecuta la reapertura ingresando un motivo de al menos 15 caracteres, indicando Acta Oficial emitida y un documento UGEL válido
- **THEN** el sistema pasa el trimestre a `Cierre Preliminar`, lo marca como `Reabierto`, despublica la libreta y registra el evento `Reapertura` en auditoría con motivo, documento UGEL y rol `Dirección`

#### Scenario: Rechazo a Dirección cuando intenta una transición regular de trimestre (RF05, AC04)
- **GIVEN** un usuario autenticado con rol `Dirección` y un trimestre en estado `En Evaluación`
- **WHEN** intenta avanzar el trimestre hacia `Cierre Preliminar` o `Cerrado`
- **THEN** el sistema deniega la operación con estado HTTP `403` en formato Problem Details sin modificar el trimestre
