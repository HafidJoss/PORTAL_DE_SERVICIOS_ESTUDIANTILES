# identidad Specification

## Purpose
Definir los comportamientos observables del módulo de identidad para el portal web del estudiante: ingreso por DNI, activación de cuenta con código de un solo uso y aviso de privacidad, protección de rutas, cierre de sesión, consulta de datos personales y cambio de contraseña.

## Requirements

### Requirement: Ingreso del estudiante mediante DNI y contraseña (RF14, AC04)
El sistema SHALL permitir al estudiante iniciar sesión ingresando su DNI de 8 dígitos numéricos y su contraseña, ofreciendo mostrar u ocultar la contraseña, recordar el DNI en el navegador y consultar la indicación de que solo el Administrador restablece contraseñas.

#### Scenario: Ingreso exitoso con DNI y contraseña válidos
- GIVEN el estudiante está en la pantalla de ingreso
- WHEN ingresa un DNI de 8 dígitos válido, su contraseña y confirma el envío
- THEN el sistema autentica la sesión contra el servicio de identidad y redirige a la vista de inicio del portal

#### Scenario: Rechazo en el formulario por DNI con formato inválido o contraseña vacía
- GIVEN el estudiante está en la pantalla de ingreso
- WHEN ingresa un DNI con menos de 8 dígitos o deja la contraseña vacía e intenta ingresar
- THEN el sistema muestra un mensaje de validación claro y no envía la petición de inicio de sesión

#### Scenario: Rechazo por credenciales incorrectas o cuenta bloqueada desde la API
- GIVEN el estudiante envía credenciales de ingreso
- WHEN el servicio de identidad responde con un error Problem Details (como `401` o `429`)
- THEN el sistema muestra el detalle del error en la pantalla de ingreso sin autenticar la sesión

#### Scenario: Consulta de ayuda para contraseña olvidada (RF14)
- GIVEN el estudiante está en la pantalla de ingreso
- WHEN selecciona la opción "¿Olvidaste tu contraseña?"
- THEN el sistema muestra el aviso informativo indicando que solo el Administrador puede restablecerla y que debe acudir a Secretaría con su DNI

### Requirement: Activación de cuenta con código de un solo uso y aviso de privacidad (RF14, RF29, AC04)
El sistema SHALL permitir activar una cuenta nueva ingresando DNI, código de un solo uso, nueva contraseña de al menos 8 caracteres y su confirmación, exigiendo la aceptación expresa del Aviso de privacidad cuyo texto completo pueda leerse en pantalla antes de aceptar.

#### Scenario: Lectura del Aviso de privacidad desde el formulario de activación (RF29)
- GIVEN el estudiante se encuentra en la pestaña de activación de cuenta
- WHEN selecciona el enlace "Aviso de privacidad"
- THEN el sistema muestra un diálogo con el contenido institucional vigente sobre tratamiento de datos personales conforme a la Ley N.º 29733 y su reglamento

#### Scenario: Activación exitosa de cuenta
- GIVEN el estudiante ingresa un DNI de 8 dígitos, un código de 6 caracteres, una contraseña de al menos 8 caracteres coincidente con su confirmación y marca la aceptación del Aviso de privacidad
- WHEN envía el formulario de activación y el servicio responde positivamente
- THEN el sistema muestra la confirmación de "Cuenta activada" con la acción para volver a la pestaña de ingreso

#### Scenario: Bloqueo de activación por datos inválidos o falta de aceptación de privacidad
- GIVEN el estudiante completa el formulario de activación
- WHEN la nueva contraseña tiene menos de 8 caracteres, no coincide con la confirmación o no marca la aceptación del Aviso de privacidad
- THEN el sistema impide el envío, señala el motivo específico y mantiene al usuario en el formulario

### Requirement: Protección de rutas privadas y cierre de sesión (RF14, AC04)
El sistema MUST restringir las rutas internas del portal a usuarios con sesión activa, reflejar el nombre completo y grado/sección del usuario autenticado en la navegación y permitir cerrar sesión en cualquier momento desde escritorio o móvil.

#### Scenario: Redirección al ingreso cuando no existe sesión activa
- GIVEN un usuario no autenticado intenta acceder a una ruta interna del portal (como `/inicio` o `/configuracion`)
- WHEN la verificación de sesión indica que no está autenticado
- THEN el sistema redirige al usuario a la pantalla de ingreso sin mostrar contenido protegido

#### Scenario: Cierre de sesión desde la navegación del portal
- GIVEN el estudiante navega autenticado dentro del portal
- WHEN acciona el botón "Cerrar sesión"
- THEN el sistema invoca el cierre de sesión en el servicio de identidad, limpia la caché de sesión y redirige a la pantalla de ingreso

### Requirement: Configuración personal, preferencias locales y cambio de contraseña (RF14, RC07, RC08)
La vista de configuración del estudiante SHALL mostrar su avatar de iniciales (sin subida de fotografías) y sus datos personales en solo lectura, permitir alternar el tema claro/oscuro y sus preferencias de avisos en el navegador, y permitir actualizar su propia contraseña validando la contraseña actual y los requisitos de seguridad.

#### Scenario: Visualización de datos personales en solo lectura sin subida de foto (RC07, RC08)
- GIVEN el estudiante autenticado abre la pantalla de configuración
- WHEN se renderiza su perfil
- THEN ve su avatar con iniciales, sus datos personales (nombres, apellidos, DNI, código de estudiante, grado/sección y tutor) en modo de solo lectura con la indicación de acudir a Secretaría para correcciones, y no existe opción para subir imágenes

#### Scenario: Persistencia de preferencias de avisos en el navegador
- GIVEN el estudiante está en la pantalla de configuración
- WHEN desactiva el interruptor de avisos para "Asistencia" y vuelve a cargar la vista
- THEN la preferencia desactivada para "Asistencia" se mantiene recordada en el navegador

#### Scenario: Cambio exitoso de contraseña propia (RF14)
- GIVEN el estudiante autenticado está en configuración
- WHEN ingresa su contraseña actual, una nueva contraseña de al menos 8 caracteres y su confirmación coincidente, y guarda los cambios
- THEN el sistema envía la solicitud al servicio de identidad, limpia los campos del formulario y confirma que la contraseña fue actualizada

#### Scenario: Rechazo de cambio de contraseña por validación local o error de la API
- GIVEN el estudiante intenta cambiar su contraseña
- WHEN la nueva contraseña tiene menos de 8 caracteres, difiere de la confirmación o el servicio devuelve un error Problem Details (como contraseña actual incorrecta)
- THEN el sistema muestra el mensaje de error sin limpiar la sesión vigente

### Requirement: Ingreso y perfil de sesión del docente mediante DNI (RF14, AC04)
El sistema SHALL permitir al docente autenticar su sesión mediante su DNI de 8 dígitos numéricos y contraseña, exponiendo en la sesión su identificador docente, especialidad, nivel educativo y secciones asignadas sin afectar las credenciales ni los datos de sesión del estudiante.

#### Scenario: Ingreso exitoso de docente con DNI y contraseña válidos
- **GIVEN** un docente con cuenta activa está en la pantalla de ingreso
- **WHEN** ingresa su DNI de 8 dígitos válido y su contraseña y confirma el envío
- **THEN** el servicio de identidad responde con su perfil `Docente` (especialidad, nivel educativo y secciones a cargo) y el portal redirige a la vista de inicio correspondiente al rol docente

#### Scenario: Protección de rutas docentes sin sesión o con rol distinto
- **GIVEN** un usuario sin sesión activa o autenticado con un rol distinto a `Docente`
- **WHEN** intenta consultar o renderizar recursos exclusivos del tablero docente
- **THEN** el sistema bloquea la visualización del flujo docente y redirige al ingreso o al inicio de su rol correspondiente

### Requirement: Configuración personal y preferencias del docente en solo lectura (RF14, RC07, RC08)
La vista de configuración del docente SHALL mostrar su avatar de iniciales sin subida de fotografías (`RC08`), presentar sus datos laborales y secciones a cargo en modo de solo lectura con la indicación de acudir a Secretaría para correcciones, permitir alternar el tema claro/oscuro y sus avisos locales, y permitir el cambio de su propia contraseña.

#### Scenario: Visualización de perfil docente en configuración sin subida de imagen (RC07, RC08)
- **GIVEN** un docente autenticado abre la pantalla de configuración
- **WHEN** se renderiza su ficha de perfil
- **THEN** visualiza su avatar de iniciales, nombres, apellidos, DNI, especialidad, nivel educativo y secciones asignadas en solo lectura sin controles para cargar fotografías de perfil

### Requirement: Ingreso y vínculo multi-hijo del apoderado mediante DNI (RF01, RF14, AC04, DA05)
El sistema SHALL autenticar la sesión del apoderado por DNI de 8 dígitos y contraseña, exponiendo `apoderado_id` y la lista de `hijos_vinculados` (relación N:M) para consultar únicamente a sus menores asignados sin alterar los flujos de `Estudiante` ni `Docente`.

#### Scenario: Autenticación exitosa de apoderado con múltiples hijos vinculados
- **GIVEN** un apoderado con dos menores vinculados accede a `/ingresar`
- **WHEN** ingresa su DNI de 8 dígitos válido y su contraseña y confirma el envío
- **THEN** el servicio de identidad devuelve el perfil `Apoderado` con `apoderado_id` y sus dos menores en `hijos_vinculados`, redirigiendo al inicio del portal familiar

#### Scenario: Protección de rutas de apoderado sin sesión o con rol distinto
- **GIVEN** una sesión perteneciente a un rol distinto a `Apoderado` o sin menores vinculados
- **WHEN** intenta consultar o renderizar recursos exclusivos del tablero de apoderado
- **THEN** el sistema bloquea la visualización del flujo familiar y muestra un aviso o redirige al inicio de su rol correspondiente

### Requirement: Configuración personal y lista de menores del apoderado en solo lectura (RF14, RC07, RC08)
La vista de configuración del apoderado SHALL mostrar su avatar de iniciales sin subida de fotografías (`RC08`), sus datos personales y la lista de menores vinculados en solo lectura, además de preferencias locales de tema y avisos y cambio de contraseña propia.

#### Scenario: Visualización de perfil familiar en configuración sin subida de imagen (RC07, RC08)
- **GIVEN** un apoderado autenticado abre `/configuracion`
- **WHEN** se renderiza su ficha de perfil
- **THEN** visualiza su avatar de iniciales, sus datos personales y sus hijos vinculados con grado/sección y tutor en solo lectura sin controles para cargar fotos

### Requirement: Ingreso y perfil de sesión del Administrador mediante DNI (RF14, AC04)
El sistema SHALL autenticar la sesión del `Administrador` por DNI de 8 dígitos y contraseña, exponiendo en su perfil de sesión el rol `Administrador`, la institución educativa y el alcance (`Primaria y Secundaria`), sin alterar los perfiles ni los flujos vigentes de `Estudiante`, `Docente` ni `Apoderado`.

#### Scenario: Autenticación exitosa de Administrador con DNI y contraseña válidos
- **GIVEN** un usuario con cuenta activa de rol `Administrador` se encuentra en `/ingresar`
- **WHEN** ingresa su DNI de 8 dígitos válido y su contraseña y confirma el ingreso
- **THEN** el servicio de identidad responde con el perfil `Administrador` incluyendo institución y alcance, y el portal redirige al tablero de inicio administrativo

#### Scenario: Protección de rutas administrativas ante rol distinto o ausencia de sesión (AC04)
- **GIVEN** un usuario sin sesión activa o autenticado con un rol distinto a `Administrador`
- **WHEN** intenta acceder a rutas exclusivas de administración (como `/trimestres`)
- **THEN** el sistema bloquea el acceso y redirige a `/ingresar` o al inicio de su rol correspondiente

### Requirement: Configuración personal y avisos del Administrador en solo lectura (RF14, RC07, RC08)
La vista de configuración del `Administrador` SHALL mostrar su avatar de iniciales sin subida de fotografías (`RC08`), sus datos institucionales en solo lectura, sus preferencias locales de tema y avisos administrativos, y el formulario de cambio de contraseña propia.

#### Scenario: Visualización de perfil administrativo en configuración sin subida de imagen (RC07, RC08)
- **GIVEN** un Administrador autenticado abre `/configuracion`
- **WHEN** se renderiza su ficha de perfil
- **THEN** visualiza su avatar de iniciales, nombres, apellidos, DNI, rol, institución y alcance en solo lectura, los cuatro interruptores de avisos administrativos y ningún control para cargar fotografías

### Requirement: Autenticación en servidor con contraseña verificada y sesión en cookie segura (RF14, AC04)

El servicio de identidad SHALL autenticar al usuario solo cuando el DNI corresponde a una cuenta activa y la contraseña coincide con su hash almacenado. En ese caso SHALL emitir la sesión en una cookie httpOnly junto con un token anti-CSRF, sin revelar en los errores si el DNI existe.

#### Scenario: Ingreso correcto emite la cookie de sesión y el perfil del rol
- **GIVEN** una cuenta activa de rol `Apoderado` con DNI `40871256`, una contraseña registrada y dos estudiantes vinculados
- **WHEN** se envía `POST /api/v1/identidad/login` con ese DNI y la contraseña correcta
- **THEN** la respuesta es `200` con `autenticado = true`, rol `Apoderado`, `apoderado_id` y los dos `hijos_vinculados`
- **AND** la respuesta establece la cookie httpOnly `__session` y la cookie `csrf_token`
- **AND** se actualiza la fecha de último acceso de la cuenta

#### Scenario: Credenciales incorrectas o DNI inexistente responden igual
- **GIVEN** una cuenta activa con DNI `72458193`
- **WHEN** se envía el login con una contraseña incorrecta o con un DNI no registrado
- **THEN** ambas respuestas son `401` en formato Problem Details con el mismo mensaje y sin cookie de sesión

#### Scenario: Cuenta pendiente de activación o bloqueada por el Administrador
- **GIVEN** una cuenta en estado `pendiente` sin contraseña y otra en estado `bloqueada`
- **WHEN** se intenta ingresar con cada una
- **THEN** la cuenta pendiente recibe `401` y la cuenta bloqueada, con la contraseña correcta, recibe `403` indicando acudir a Secretaría

#### Scenario: Consulta de sesión sin cookie válida
- **GIVEN** una petición sin cookie `__session`, con un token alterado o con un token vencido
- **WHEN** se consulta `GET /api/v1/identidad/sesion`
- **THEN** el servicio responde `401` en formato Problem Details

---

### Requirement: Bloqueo temporal por intentos fallidos de ingreso (RF14, ADR-004)

El servicio de identidad SHALL bloquear temporalmente el ingreso de una cuenta tras 5 intentos fallidos consecutivos, durante 15 minutos, y reiniciar el contador con un ingreso correcto.

#### Scenario: Quinto intento fallido bloquea la cuenta
- **GIVEN** una cuenta activa con 4 intentos fallidos consecutivos
- **WHEN** se envía un quinto login con contraseña incorrecta y luego un login con la contraseña correcta
- **THEN** el quinto intento responde `401`
- **AND** el intento siguiente responde `429` aunque la contraseña sea correcta, mientras no transcurran 15 minutos

#### Scenario: Ingreso correcto reinicia el contador
- **GIVEN** una cuenta activa con 3 intentos fallidos y sin bloqueo vigente
- **WHEN** ingresa con la contraseña correcta
- **THEN** el ingreso responde `200` y el contador de intentos vuelve a 0

---

### Requirement: Renovación, vencimiento e invalidación de la sesión (RF14, ADR-004)

La sesión SHALL durar 30 minutos renovables con la actividad, hasta un máximo de 8 horas desde el ingreso. Cerrar sesión, cambiar la contraseña, bloquear la cuenta o restablecerla MUST invalidar todos los tokens emitidos antes.

#### Scenario: Actividad cercana al vencimiento renueva la cookie sin superar 8 horas
- **GIVEN** una sesión iniciada hace 2 horas cuyo token vence en menos de 15 minutos
- **WHEN** se consulta `GET /api/v1/identidad/sesion`
- **THEN** la respuesta es `200` y reemite la cookie con un vencimiento de 30 minutos más
- **AND** una sesión iniciada hace más de 8 horas responde `401`

#### Scenario: Cerrar sesión invalida el token en todos los dispositivos
- **GIVEN** un usuario con dos sesiones abiertas con la misma cuenta
- **WHEN** cierra sesión desde una de ellas con su token anti-CSRF
- **THEN** la respuesta es `200` y borra las cookies
- **AND** la otra sesión recibe `401` al consultar `GET /api/v1/identidad/sesion`

#### Scenario: Cambio de contraseña exige la contraseña actual
- **GIVEN** un usuario autenticado
- **WHEN** solicita el cambio con una contraseña actual incorrecta, y después con la correcta y una nueva de al menos 8 caracteres
- **THEN** el primer intento responde `422` sin cambios
- **AND** el segundo responde `200`, invalida las demás sesiones, mantiene la sesión en curso y permite ingresar solo con la contraseña nueva

---

### Requirement: Protección anti-CSRF en operaciones autenticadas (RF14, ADR-004)

Toda operación autenticada que modifique datos (POST, PUT, PATCH o DELETE) SHALL exigir el header `X-CSRF-Token` con el valor emitido al iniciar sesión.

#### Scenario: Mutación autenticada sin token anti-CSRF
- **GIVEN** un usuario con cookie de sesión válida
- **WHEN** envía `POST /api/v1/identidad/logout` sin el header `X-CSRF-Token`, o con un valor distinto
- **THEN** el servicio responde `403` en formato Problem Details y la sesión sigue vigente

---

### Requirement: Activación persistente con código de un solo uso y aceptación del aviso (RF14, RF29)

El servicio de identidad SHALL activar una cuenta pendiente solo con un código vigente y no usado, que se guarda como hash y vence a las 72 horas. Al activar SHALL registrar la contraseña, consumir el código y guardar la aceptación del aviso de privacidad vigente.

#### Scenario: Activación correcta habilita el ingreso
- **GIVEN** una cuenta pendiente con un código de activación vigente
- **WHEN** se envía `POST /api/v1/identidad/activar` con el DNI, el código, una contraseña de al menos 8 caracteres y `acepta_privacidad = true`
- **THEN** la respuesta es `200` con `activada = true`
- **AND** la cuenta queda activa con la aceptación del aviso vigente registrada
- **AND** el ingreso con la contraseña nueva responde `200`

#### Scenario: Código usado, vencido o incorrecto
- **GIVEN** una cuenta pendiente
- **WHEN** se intenta activar con un código ya usado, vencido o distinto del emitido, o sin aceptar el aviso
- **THEN** el servicio responde `422` en formato Problem Details y la cuenta sigue pendiente

---

### Requirement: Registro de inicios y cierres de sesión en logs estructurados (RF29, ADR-005)

El servicio de identidad SHALL registrar en logs estructurados cada inicio de sesión correcto o fallido, cada cierre de sesión, cada activación y cada cambio de contraseña, con fecha y hora, usuario, DNI enmascarado e IP, sin escribirlos en la bitácora de cambios críticos.

#### Scenario: Ingreso fallido queda registrado en el log de accesos
- **GIVEN** una cuenta activa
- **WHEN** se envía un login con contraseña incorrecta desde la IP `181.65.22.14`
- **THEN** el log `portal.accesos` contiene un evento `inicioFallido` con la IP, la fecha y hora y el DNI enmascarado
- **AND** no se crea ningún evento en la bitácora de auditoría
