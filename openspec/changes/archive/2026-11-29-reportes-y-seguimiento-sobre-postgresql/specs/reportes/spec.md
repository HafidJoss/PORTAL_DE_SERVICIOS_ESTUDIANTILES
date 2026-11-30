## ADDED Requirements

### Requirement: Generación idempotente de libretas PDF y almacenamiento privado firmado (RF15, RF27, RF29, RF30, ADR-002, ADR-003)

El módulo de reportes SHALL generar de forma asíncrona e idempotente por `claveIdempotencia` las libretas PDF por lote de sección en almacenamiento privado con `rutaStorageUuid`, emitir URL firmada de 15 minutos solo cuando `libretaPublicada` es verdadero (`404` o `409` en caso contrario), reemitir ante reapertura (`RF30`) y registrar cada descarga en `portal.accesos` (`RF29`).

#### Scenario: Generación asíncrona e idempotente por lote de sección y reemisión tras reapertura
- **GIVEN** un trimestre cerrado por lote de sección con una `claveIdempotencia` determinada
- **WHEN** se procesa la tarea de generación de libretas y posteriormente ocurre un reintento con la misma `claveIdempotencia`, o una reapertura del trimestre (`RF30`) con nuevo cierre
- **THEN** la ejecución inicial persiste cada libreta en estado generado con su `rutaStorageUuid` privada, el reintento idempotente no duplica registros ni archivos, y el cierre posterior a la reapertura genera una nueva versión de libreta con `generadaEn` actualizado

#### Scenario: Descarga con URL firmada de 15 minutos cuando la libreta está publicada
- **GIVEN** un estudiante o apoderado autorizado para un trimestre donde `libretaPublicada` es verdadero y la libreta tiene `rutaStorageUuid` generada
- **WHEN** solicita la descarga de la libreta trimestral
- **THEN** el servicio responde `200` con una URL temporal firmada vigente por 900 segundos (`RC05`) sin exponer rutas públicas permanentes y registra el evento de descarga en `portal.accesos` (`RF29`)

#### Scenario: Rechazo de descarga cuando el trimestre no está publicado o la libreta no existe
- **GIVEN** un estudiante o apoderado autorizado cuyo trimestre tiene `libretaPublicada` en falso o sin libreta generada
- **WHEN** solicita la URL firmada de descarga
- **THEN** el servicio rechaza la solicitud con `409` o `404` en formato Problem Details sin emitir enlace temporal ni registrar descarga exitosa

#### Scenario: Bloqueo de acceso por pertenencia o rol sin permiso (DA05, AC04)
- **GIVEN** un apoderado que solicita la descarga de un estudiante no vinculado o un usuario sin rol autorizado
- **WHEN** invoca los endpoints de consulta o descarga de libretas
- **THEN** el servicio responde `403` en formato Problem Details (`RFC 9457`) y no emite ninguna URL firmada

---

### Requirement: Exportación de actas preliminares y plantilla SIAGIE por alcance de rol (RF16, RF29, RC06, AC04)

El módulo de reportes MUST generar actas preliminares y plantillas Excel SIAGIE (`RC06`) mediante URL firmada de 15 minutos, permitiendo al `Docente` descargar solo sus asignaturas y secciones asignadas y a `Secretaría Académica` o `Dirección` la sección completa, rechazando con `409` si faltan competencias confirmadas o `403` fuera de alcance, y registrando cada descarga en `portal.accesos` (`RF29`).

#### Scenario: Docente exporta plantilla SIAGIE o acta preliminar de su asignatura y sección asignada
- **GIVEN** un `Docente` autenticado y asignado a una sección cuyas competencias de su asignatura en el trimestre están confirmadas
- **WHEN** solicita la exportación en formato `excel_siagie` o `acta_preliminar`
- **THEN** el servicio genera el documento en almacenamiento privado, responde `200` con la URL firmada vigente por 900 segundos y registra la exportación en `portal.accesos` (`RF29`)

#### Scenario: Secretaría Académica o Dirección exporta la sección completa
- **GIVEN** una sesión válida de `Secretaría Académica` o `Dirección` y una sección con todas las competencias confirmadas en el trimestre
- **WHEN** solicita la exportación institucional de la sección completa en formato `excel_siagie` o `acta_preliminar`
- **THEN** el servicio genera el archivo con todas las áreas y competencias de la sección, responde `200` con la URL firmada de 15 minutos y registra la exportación en `portal.accesos` (`RF29`)

#### Scenario: Rechazo por competencias pendientes de confirmación al exportar
- **GIVEN** una sección y trimestre donde aún existen competencias sin confirmar en `evaluacion`
- **WHEN** un docente, `Secretaría Académica` o `Dirección` solicita la exportación
- **THEN** el servicio rechaza la operación con `409` en formato Problem Details indicando que el cierre de competencias está incompleto

#### Scenario: Rechazo por sección o asignatura fuera del alcance del rol
- **GIVEN** un `Docente` que solicita exportar una sección o asignatura que no tiene asignada, o un usuario con rol `Estudiante`, `Apoderado` o `Auxiliar`
- **WHEN** invoca los endpoints de exportación de actas o plantilla SIAGIE
- **THEN** el servicio rechaza la petición con `403` en formato Problem Details sin generar documento ni URL firmada
