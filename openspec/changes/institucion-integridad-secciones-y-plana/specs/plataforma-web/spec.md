# Spec Delta

## ADDED Requirements

### Requirement: Contrato de catálogo con personal referido por identificador (RC03, AC06)
La API SHALL declarar en OpenAPI que la creación y actualización de secciones y la actualización de la plana docente reciben al personal por identificador (`tutor_id`, `auxiliar_id`, `titular_id` y `suplente_id`), y que las consultas de secciones y de plana devuelven el personal disponible como objetos con identificador, nombre y estado.

#### Scenario: Esquema OpenAPI declara identificadores de personal (RC03, AC06)
- **GIVEN** la API expone su esquema OpenAPI vigente
- **WHEN** se inspeccionan los esquemas de entrada de `POST` y `PATCH /api/v1/institucion/secciones` y de `PATCH /api/v1/institucion/asignaciones`
- **THEN** reciben identificadores de personal y no nombres, y las salidas de `GET /api/v1/institucion/secciones` y `GET /api/v1/institucion/asignaciones` listan el personal disponible con `id`, `nombre` y `estado`

### Requirement: Selección de personal y alertas en el Catálogo escolar (RC01, AC07)
Las pestañas `Secciones` y `Asignaciones docentes` del Portal de Administración SHALL enviar el identificador del personal elegido, mostrar el estado `Pendiente de activación` junto al nombre y mostrar las alertas de personal bloqueado y los rechazos `409` y `422` con el detalle de la API.

#### Scenario: Homónimos se distinguen al elegir tutor (AC07)
- **GIVEN** dos docentes con el mismo nombre, uno activo y otro pendiente de activación
- **WHEN** el Administrador abre el formulario `Nueva sección`
- **THEN** la lista de tutores muestra ambos, distinguidos por el estado y por su DNI, y la sección se crea con el docente exacto elegido

#### Scenario: Rechazo al eliminar una sección con historial se muestra en pantalla (AC07)
- **GIVEN** el Administrador intenta eliminar una sección vacía con historial
- **WHEN** la API responde `409`
- **THEN** la vista muestra el detalle `La sección tiene historial` y la sección sigue en el listado
