## ADDED Requirements

### Requirement: Registro diario de asistencia por sección para el Auxiliar (RF19, HU11, AC04, AC07)
El sistema SHALL permitir al rol Auxiliar consultar la nómina diaria de sus secciones asignadas y registrar de forma masiva la asistencia del día (`P`, `T`, `F`, `FJ`, `TJ`, `FE`), garantizando un único registro por estudiante y fecha con actualización idempotente y rechazando accesos fuera de sus secciones o roles no autorizados.

#### Scenario: Consulta diaria y registro masivo idempotente en sección asignada (RF19, HU11, AC07)
- **GIVEN** un usuario con rol `Auxiliar` asignado a una sección con estudiantes activos en el año lectivo vigente
- **WHEN** consulta la nómina diaria de una fecha, registra de forma masiva códigos válidos (`P`, `T`, `F`, `FJ`, `TJ`, `FE`) y posteriormente reenvía una corrección para la misma fecha
- **THEN** el sistema persiste exactamente un registro por estudiante y fecha, actualiza idempotente el mismo día sin duplicar registros y refleja los cambios en la consulta mensual del estudiante y su apoderado

#### Scenario: Rechazo por sección no asignada o rol distinto al Auxiliar (AC04)
- **GIVEN** un `Auxiliar` que intenta consultar o registrar asistencia en una sección no asignada, o un usuario autenticado con rol distinto a `Auxiliar`
- **WHEN** envía la solicitud de consulta diaria o registro masivo de asistencia
- **THEN** el sistema rechaza la operación con estado HTTP `403` en formato Problem Details (`RFC 9457`) sin alterar los registros existentes

#### Scenario: Rechazo por código de asistencia inválido o estudiante fuera de nómina
- **GIVEN** un `Auxiliar` autorizado operando sobre una de sus secciones asignadas
- **WHEN** envía un código fuera de `P`, `T`, `F`, `FJ`, `TJ` y `FE` o incluye un estudiante que no pertenece a la nómina activa de la sección
- **THEN** el sistema rechaza la solicitud con estado HTTP `422` en formato Problem Details sin aplicar cambios parciales

### Requirement: Revisión y resolución de justificaciones escritas por el Auxiliar (RF19, RF20, RF18, AC04)
El sistema SHALL permitir al Auxiliar revisar las solicitudes de justificación escritas de sus secciones asignadas para aprobarlas (convirtiendo `F` en `FJ` o `T` en `TJ` con respuesta) o rechazarlas con respuesta obligatoria, registrando auditoría de la resolución y bloqueando dobles resoluciones o accesos ajenos.

#### Scenario: Aprobación de justificación con actualización de asistencia y auditoría (RF19, RF18)
- **GIVEN** una solicitud de justificación en estado `en_revision` asociada a una falta (`F`) o tardanza (`T`) de un estudiante perteneciente a una sección asignada al `Auxiliar`
- **WHEN** el `Auxiliar` aprueba la justificación ingresando una respuesta válida
- **THEN** la solicitud pasa al estado `aprobada`, el registro diario cambia de `F` a `FJ` (o de `T` a `TJ`), y se registra un evento en auditoría con fecha, hora, usuario, rol, IP de origen y valores anterior y nuevo

#### Scenario: Rechazo de justificación con respuesta obligatoria y auditoría (RF19, RF18)
- **GIVEN** una solicitud de justificación en estado `en_revision` de una sección asignada al `Auxiliar`
- **WHEN** el `Auxiliar` intenta rechazarla sin respuesta y luego envía el rechazo con una respuesta válida de al menos 5 caracteres
- **THEN** la petición sin respuesta falla con estado HTTP `422` Problem Details, y con respuesta válida pasa a `rechazada` manteniendo el código original (`F` o `T`) y registrando el evento en auditoría

#### Scenario: Bloqueo de doble resolución y acceso fuera de secciones asignadas (AC04)
- **GIVEN** una solicitud de justificación ya resuelta (`aprobada` o `rechazada`), o una solicitud perteneciente a una sección no asignada al `Auxiliar`
- **WHEN** el `Auxiliar` intenta aprobar o rechazar dicha solicitud
- **THEN** el sistema responde con estado HTTP `409` Problem Details si la solicitud ya fue resuelta, o `403` Problem Details si corresponde a una sección ajena
