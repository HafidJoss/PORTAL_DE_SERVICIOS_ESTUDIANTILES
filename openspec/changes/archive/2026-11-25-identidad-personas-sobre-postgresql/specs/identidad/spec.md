## ADDED Requirements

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
