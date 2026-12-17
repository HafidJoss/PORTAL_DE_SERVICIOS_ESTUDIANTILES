# Spec Delta

## MODIFIED Requirements

### Requirement: Gestión de secciones del catálogo escolar por nivel y grado (RF03, RF18, HU08, AC04)
El sistema SHALL permitir al `Administrador` consultar las secciones por nivel (`Primaria` y `Secundaria`) y grado, crear una nueva sección en una letra disponible (`A–P`) con tutor y auxiliar, actualizar su personal a cargo y eliminar únicamente secciones sin estudiantes asignados ni historial registrado, registrando cada cambio en auditoría. El tutor y el auxiliar se indican por su identificador de personal; el tutor MUST tener cargo `Docente` y el auxiliar cargo `Auxiliar`, salvo en `Primaria`, donde el auxiliar puede quedar a cargo del tutor.

#### Scenario: Creación válida de sección en letra libre con registro de auditoría (RF03, RF18)
- **GIVEN** el Administrador consulta el grado `1.°` de `Secundaria` donde existe al menos una letra disponible entre `A` y `P`
- **WHEN** crea una nueva sección seleccionando una letra libre, un tutor y un auxiliar
- **THEN** el sistema registra la sección, la devuelve en el listado del grado y registra un evento de tipo `Asignación` en la bitácora de auditoría con fecha, hora, usuario, IP y cambio `—` → `Creada`

#### Scenario: Bloqueo de eliminación cuando la sección aún tiene estudiantes (RF03)
- **GIVEN** una sección tiene uno o más estudiantes asignados
- **WHEN** el Administrador solicita eliminar dicha sección
- **THEN** el sistema rechaza la eliminación con estado HTTP `409` en formato Problem Details indicando que debe mover o retirar primero a los estudiantes

#### Scenario: Eliminación exitosa de una sección vacía con auditoría (RF03, RF18)
- **GIVEN** una sección (como `1.° P`) no tiene estudiantes asignados
- **WHEN** el Administrador confirma su eliminación
- **THEN** el sistema elimina la sección del catálogo y registra el evento de eliminación en la bitácora de auditoría

#### Scenario: Rechazo de duplicado de letra o rol no autorizado (AC04)
- **GIVEN** una solicitud para crear una sección cuya letra ya existe en el mismo nivel/grado, o enviada por un rol distinto a `Administrador`
- **WHEN** la API valida la petición
- **THEN** responde `409` para letra duplicada o `403` en formato Problem Details para rol no autorizado

#### Scenario: Rechazo de eliminación de una sección vacía con historial (RF03)
- **GIVEN** la sección `3.° C` no tiene estudiantes asignados, pero tuvo asistencia registrada, actividades, niveles o reportes
- **WHEN** el Administrador solicita eliminarla
- **THEN** el sistema responde `409` en formato Problem Details indicando que la sección tiene historial y no puede eliminarse, sin modificar la sección ni su plana docente, sin registrar auditoría y sin responder `500`

#### Scenario: Rechazo de tutor o auxiliar con cargo incorrecto (RF03)
- **GIVEN** el personal activo incluye al auxiliar `Héctor Palomino Ayala` y al administrador `Marco Ayala Sulca`
- **WHEN** el Administrador crea o actualiza una sección de `Secundaria` indicando como tutor a Héctor o a Marco, o como auxiliar a un docente
- **THEN** el sistema responde `422` en formato Problem Details indicando el cargo requerido, sin crear ni modificar la sección ni registrar auditoría

#### Scenario: Personal referido por identificador inexistente o de una cuenta bloqueada (RF03)
- **GIVEN** un identificador de personal que no existe o que pertenece a una cuenta bloqueada
- **WHEN** el Administrador lo indica como tutor o auxiliar
- **THEN** el sistema responde `422` en formato Problem Details sin modificar la sección

#### Scenario: Homónimos se distinguen por identificador (RF03)
- **GIVEN** dos docentes activos con el mismo nombre completo
- **WHEN** el Administrador elige como tutor a uno de ellos por su identificador
- **THEN** la sección queda con ese docente exacto como tutor y el listado devuelve su identificador

### Requirement: Asignación de docentes titulares y suplentes por sección y asignatura (RF03, RF18, HU08, AC04)
El sistema SHALL permitir al `Administrador` consultar y actualizar al docente titular y al suplente de cada asignatura en una sección, resaltando alertas de asignaturas sin titular o con titular con licencia sin suplente y registrando cada cambio en la bitácora de auditoría. Solo se listan y asignan las asignaturas activas del nivel de la sección. El titular y el suplente se indican por identificador de personal, MUST tener cargo `Docente` y MUST ser personas distintas.

#### Scenario: Actualización de docente suplente con alerta de licencia y registro en auditoría (RF03, RF18)
- **GIVEN** una asignatura en `2.° A` muestra alerta por docente titular con licencia sin suplente
- **WHEN** el Administrador selecciona un docente suplente
- **THEN** el sistema guarda la asignación, elimina la alerta y registra un evento de tipo `Asignación` en auditoría con los valores antes y después

#### Scenario: Rechazo de actualización de asignaciones para roles no autorizados (AC04)
- **GIVEN** un usuario autenticado con rol distinto a `Administrador`
- **WHEN** intenta consultar o modificar las asignaciones docentes del catálogo
- **THEN** el sistema responde con estado HTTP `403` en formato Problem Details sin alterar la plana docente

#### Scenario: La plana docente omite las áreas inactivas (RF03)
- **GIVEN** el área `Inglés como lengua extranjera` de `Secundaria` está inactiva
- **WHEN** el `Administrador` consulta la plana docente de una sección de `Secundaria` o intenta asignarle un titular en esa área
- **THEN** la consulta no lista el área y la asignación responde `422` en formato Problem Details indicando que el área está inactiva

#### Scenario: Rechazo de titular o suplente que no es docente (RF03)
- **GIVEN** el personal activo incluye al auxiliar `Héctor Palomino Ayala`
- **WHEN** el Administrador lo indica como titular o suplente de `Comunicación` en `3.° C`
- **THEN** el sistema responde `422` en formato Problem Details indicando que se requiere cargo `Docente`, sin modificar la plana ni registrar auditoría

#### Scenario: Rechazo del mismo docente como titular y suplente (RF03)
- **GIVEN** `Julio Gamboa Rojas` es titular de `Matemática` en `3.° C`
- **WHEN** el Administrador lo indica también como suplente de `Matemática` en `3.° C`, o envía el mismo identificador en ambos campos
- **THEN** el sistema responde `422` en formato Problem Details indicando que titular y suplente deben ser distintos, sin modificar la plana

## ADDED Requirements

### Requirement: Disponibilidad y alertas del personal asignable (RF03, RF14, HU08, AC04)
El sistema SHALL devolver, en las consultas de secciones y de plana docente, el personal asignable con su identificador, nombre y estado de cuenta. Se ofrece el personal activo y el pendiente de activación marcado como tal, y no se ofrece el bloqueado. Si personal bloqueado sigue asignado, la sección o la asignatura muestra una alerta.

#### Scenario: Docente pendiente de activación disponible y marcado (RF03)
- **GIVEN** la docente `Lucía Tineo Prado` tiene su cuenta pendiente de activación
- **WHEN** el Administrador consulta las secciones de un grado o la plana docente de una sección
- **THEN** Lucía figura entre los docentes disponibles con estado `pendiente` y puede asignarse como tutora, titular o suplente

#### Scenario: Personal bloqueado no se ofrece y su asignación vigente genera alerta (RF03, RF14)
- **GIVEN** el docente `Julio Gamboa Rojas` es tutor de `3.° B` y titular de `Matemática` en `3.° B`
- **WHEN** su cuenta se bloquea y el Administrador consulta las secciones de `3.°` y la plana de `3.° B`
- **THEN** Julio no figura entre los docentes disponibles, la sección `3.° B` muestra la alerta `Tutor(a) bloqueado` y la asignatura `Matemática` muestra la alerta `Docente bloqueado`, contada en las alertas pendientes de la sección

#### Scenario: Al desbloquear la cuenta desaparece la alerta (RF03)
- **GIVEN** la sección `3.° B` muestra la alerta por docente bloqueado
- **WHEN** la cuenta del docente vuelve a estado activo
- **THEN** las consultas de la sección y de la plana dejan de mostrar la alerta
