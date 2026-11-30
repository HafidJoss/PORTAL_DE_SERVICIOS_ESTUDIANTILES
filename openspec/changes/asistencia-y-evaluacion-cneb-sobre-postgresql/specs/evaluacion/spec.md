## ADDED Requirements

### Requirement: Motor CNEB de mediana cualitativa y conclusiones descriptivas en servidor (RF07, RF08, RF22)
El sistema SHALL calcular en servidor la nota del día y el nivel sugerido por competencia mediante la mediana cualitativa de criterios y capacidades (`AD`, `A`, `B`, `C`, sin promedios numéricos), exigir conclusiones descriptivas según nivel educativo y recurrencia de `C` y bloquear ediciones en trimestres cerrados.

#### Scenario: Cálculo en servidor de mediana cualitativa por criterios y capacidades (RF07)
- **GIVEN** una sesión de clase con cuatro criterios (`K1..K4`) evaluados y una competencia con múltiples capacidades publicadas en el trimestre
- **WHEN** el servidor calcula la nota del día de la sesión y el nivel sugerido de la competencia
- **THEN** ambos resultados corresponden a la mediana cualitativa sobre la escala ordenada `C < B < A < AD` sin promedios aritméticos ni escala vigesimal

#### Scenario: Validación de conclusión descriptiva obligatoria por nivel y doble C consecutiva (RF22)
- **GIVEN** un cierre de competencia en `Primaria` con nivel `B` o `C`, en `Secundaria` con nivel `C`, o un estudiante que repite `C` en dos trimestres consecutivos
- **WHEN** el docente confirma el cierre sin ingresar una conclusión descriptiva de al menos 10 caracteres o sin explicar la falta de avance ante `C` consecutiva
- **THEN** el sistema rechaza la confirmación con estado HTTP `422` en formato Problem Details sin confirmar la competencia

#### Scenario: Bloqueo de registro o ajuste cuando el trimestre está Cerrado o fuera de etapa (RF05, RF08)
- **GIVEN** un trimestre en estado `Cerrado`, o en `Cierre Preliminar` cuando se intenta registrar o calificar una nueva actividad de seguimiento diario
- **WHEN** el docente intenta registrar notas diarias o modificar niveles trimestrales
- **THEN** el sistema rechaza la operación con estado HTTP `409` en formato Problem Details sin alterar los datos almacenados

### Requirement: Bloqueo optimista y auditoría de correcciones publicadas (RF18, RF23, ADR-005)
El sistema SHALL aplicar bloqueo optimista mediante versión de concurrencia en resultados de actividades y niveles trimestrales, rechazando ediciones obsoletas con `409 Conflict` y registrando en la bitácora de auditoría toda corrección sobre un resultado o nivel ya publicado.

#### Scenario: Rechazo por conflicto de versión ante edición concurrente
- **GIVEN** dos peticiones concurrentes que leen el mismo resultado de actividad o nivel trimestral con igual versión inicial y la primera guarda su actualización incrementando la versión
- **WHEN** la segunda petición intenta guardar usando la versión inicial obsoleta
- **THEN** el sistema rechaza la segunda actualización con estado HTTP `409` en formato Problem Details indicando que el registro fue modificado previamente

#### Scenario: Auditoría transaccional al corregir un resultado o nivel publicado (RF18)
- **GIVEN** un resultado de actividad ya publicada o un nivel trimestral ya confirmado
- **WHEN** el docente corrige el calificativo o la conclusión descriptiva enviando la versión vigente
- **THEN** el sistema actualiza el registro incrementando su versión y registra en la misma transacción un evento en auditoría con fecha, hora, usuario, rol, IP de origen y valores anterior y nuevo

### Requirement: Cierre de trimestre, cierre anual y cálculo de situación final (RF05, RF08, RF28, ADR-009)
El sistema SHALL orquestar desde evaluación el cierre de trimestre validando los niveles de competencias desarrolladas, cambiando el estado a `Cerrado`, auditando y encolando post-commit el lote por sección, y al cierre anual calcular `PRO`, `PER` o `RR` sin competencias transversales o admitir decisión manual con sustento auditado.

#### Scenario: Cierre exitoso de trimestre con validación, cambio a Cerrado, auditoría y encolado post-commit (RF05, ADR-009)
- **GIVEN** un trimestre en estado `Cierre Preliminar` donde todas las competencias desarrolladas en las secciones tienen niveles confirmados y conclusiones obligatorias completas
- **WHEN** el `Administrador` ejecuta el cierre del trimestre
- **THEN** el sistema valida la completitud, cambia el trimestre a `Cerrado`, registra el evento en auditoría con usuario e IP dentro de la transacción y, tras confirmar el commit, encola de forma idempotente el lote de generación por sección

#### Scenario: Rechazo de cierre de trimestre por competencias desarrolladas sin confirmar o estado inválido (RF08)
- **GIVEN** un trimestre que no se encuentra en estado `Cierre Preliminar`, o que mantiene competencias desarrolladas sin nivel confirmado
- **WHEN** el `Administrador` solicita ejecutar el cierre del trimestre
- **THEN** el sistema rechaza la solicitud con estado HTTP `409` o `422` en formato Problem Details sin cambiar el estado del trimestre ni encolar tareas

#### Scenario: Cálculo anual de situación final PRO, PER o RR excluyendo competencias transversales (RF28)
- **GIVEN** el cierre del tercer trimestre de un año lectivo con calificaciones en competencias curriculares y competencias transversales registradas
- **WHEN** el sistema calcula la situación final anual de cada estudiante según su nivel educativo y grado
- **THEN** determina `PRO`, `PER` o `RR` evaluando exclusivamente las competencias curriculares asociadas a asignaturas y excluyendo las competencias transversales

#### Scenario: Decisión manual de situación final con sustento obligatorio y auditoría (RF28, RF18)
- **GIVEN** un estudiante en caso especial cuyo cierre anual requiere asignación manual de situación final (`PRO`, `PER` o `RR`)
- **WHEN** el usuario autorizado intenta registrar la decisión manual sin sustento y luego envía un sustento de al menos 10 caracteres
- **THEN** ante sustento insuficiente rechaza con estado HTTP `422` Problem Details, y con sustento válido persiste la situación final manual y registra un evento en auditoría con valores anterior y nuevo, usuario e IP

### Requirement: Pertenencia docente por sección y persistencia de hilos de mensajes (RF04, RF24, RF25, DA05)
El sistema SHALL verificar que el docente autenticado esté asignado como titular, suplente o tutor en la sección antes de consultar o registrar evaluaciones, observaciones o mensajes, rechazando secciones ajenas con `403` y persistiendo hilos, lecturas y respuestas en PostgreSQL.

#### Scenario: Rechazo de acceso docente a una sección no asignada (RF04, AC04)
- **GIVEN** un usuario con rol `Docente` que no figura como titular, suplente ni tutor en una sección determinada
- **WHEN** intenta consultar el panel de evaluación o registrar sesiones, actividades, observaciones, cierres o mensajes para esa sección
- **THEN** el sistema deniega la petición con estado HTTP `403` en formato Problem Details sin exponer datos ni nómina de la sección

#### Scenario: Persistencia de observaciones, mensajes, confirmaciones de lectura y respuestas en hilo (RF24, RF25)
- **GIVEN** un docente asignado a una sección que publica una observación o mensaje y un estudiante o apoderado vinculado que lo consulta
- **WHEN** el estudiante confirma la lectura y responde en el hilo, y el docente consulta sus mensajes enviados y responde en el mismo hilo
- **THEN** todas las observaciones, mensajes, confirmaciones de lectura idempotentes y respuestas quedan persistidas y actualizan el contador real de mensajes sin leer sin admitir archivos adjuntos (`RC08`)
