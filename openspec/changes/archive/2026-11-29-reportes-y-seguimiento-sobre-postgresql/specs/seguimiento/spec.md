## ADDED Requirements

### Requirement: Composición real de seguimiento multi-hijo con paginación por cursor y última visita (RF01, RF26, DA05, ADR-006, ADR-008)

El módulo de seguimiento SHALL componer en tiempo real y sin caché en servidor (`ADR-006`) las vistas de inicio, cursos y detalle para cada UUID de estudiante desde `evaluacion`, `asistencia`, `institucion` y `personas`, derivar pendientes de actividades sin entregar, persistir `ultimaVisita` por `(usuarioId, estudianteId)` y paginar novedades por cursor (`RF01`, `RF26`, `DA05`).

#### Scenario: Consulta multi-hijo con UUID distintos devuelve datos reales diferenciados
- **GIVEN** un `Apoderado` autenticado con dos hijos vinculados identificados por UUID distintos en grados y secciones diferentes
- **WHEN** consulta el inicio familiar, la grilla de cursos y el detalle de un curso para el primer hijo y luego para el segundo
- **THEN** cada respuesta refleja exclusivamente las asignaturas, docentes, niveles `AD/A/B/C`, asistencia y entregas pendientes reales del estudiante correspondiente, sin recurrir a perfiles estáticos de demostración

#### Scenario: Derivación de pendientes y actualización persistente de última visita
- **GIVEN** un estudiante o apoderado con actividades publicadas en estado pendiente de entrega y novedades generadas después de su marca `ultimaVisita`
- **WHEN** consulta el tablero de inicio y posteriormente ejecuta la acción para marcar novedades como vistas
- **THEN** los pendientes se calculan desde las actividades sin entregar y la acción actualiza `ultimaVisita` en PostgreSQL para el par `(usuarioId, estudianteId)`, reduciendo `novedades_sin_ver` a cero en consultas posteriores

#### Scenario: Paginación por cursor en novedades y bloqueo de pertenencia (DA05)
- **GIVEN** un estudiante con múltiples novedades publicadas y un segundo estudiante no vinculado al apoderado autenticado
- **WHEN** solicita novedades con un límite de página y luego envía el cursor devuelto, o intenta consultar el UUID del estudiante ajeno
- **THEN** la paginación por cursor devuelve el bloque siguiente en orden cronológico inverso sin duplicados ni omisiones, y la consulta sobre el estudiante ajeno responde `403` en formato Problem Details (`RFC 9457`)

---

### Requirement: Consulta de avance, asistencia y pendientes por sección según alcance de rol (RF31, HU17, AC04)

El módulo de seguimiento SHALL permitir consultar por sección el avance curricular, la asistencia y los pendientes (`RF31`, `HU17`), habilitando todas las secciones activas a `Dirección` y `Secretaría Académica`, únicamente su sección asignada al `Docente` tutor, y rechazando con `403` cualquier consulta de sección o rol fuera de alcance (`AC04`).

#### Scenario: Dirección o Secretaría Académica consulta el avance de cualquier sección activa
- **GIVEN** una sesión válida con rol `Dirección` o `Secretaría Académica` y secciones activas en el trimestre vigente
- **WHEN** solicita el resumen institucional de secciones o el detalle de avance, asistencia y pendientes de una sección específica
- **THEN** el servicio responde `200` con el avance de calificaciones y competencias confirmadas, el resumen de asistencia y la lista de pendientes de la sección solicitada

#### Scenario: Docente tutor accede únicamente a su sección asignada
- **GIVEN** un `Docente` autenticado designado tutor de la sección `A` y no tutor de la sección `B`
- **WHEN** solicita el avance por sección de `A` y posteriormente solicita el de `B`
- **THEN** la consulta de la sección `A` responde `200` con su avance, asistencia y pendientes, mientras la consulta de la sección `B` responde `403` en formato Problem Details

#### Scenario: Rechazo de acceso para docentes sin tutoría y roles no autorizados
- **GIVEN** un `Docente` sin tutoría sobre la sección solicitada, o un usuario con rol `Auxiliar`, `Estudiante` o `Apoderado`
- **WHEN** invoca los endpoints de avance por sección (`RF31`)
- **THEN** el servicio rechaza la operación con `403` en formato Problem Details sin exponer métricas de la sección
