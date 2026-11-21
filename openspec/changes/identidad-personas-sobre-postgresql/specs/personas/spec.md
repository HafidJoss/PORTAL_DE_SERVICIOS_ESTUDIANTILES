## MODIFIED Requirements

### Requirement: Consulta filtrable y gestión de alta/edición de cuentas por DNI (RF04, RF14, RF18, AC04)
El sistema SHALL permitir al `Administrador`, a `Dirección` y a `Secretaría Académica` consultar las cuentas persistidas, filtradas por estado (`todas`, `activa`, `pendiente`, `bloqueada`), rol y búsqueda por nombre o DNI. También SHALL permitirles:
- crear cuentas nuevas, validando nombres y apellidos, DNI único de 8 dígitos y rol permitido, y generando un código de activación de 6 caracteres que se entrega una sola vez;
- editar nombre, DNI o rol de cuentas no administradoras.

Cada cambio se registra en auditoría con el usuario, el rol y la IP reales de la sesión. `Secretaría Académica` MUST NOT crear, editar ni asignar cuentas de rol `Administrador` o `Dirección`. Nadie crea cuentas `Administrador` desde este formulario.

#### Scenario: Alta exitosa de cuenta con generación de código de activación y auditoría (RF04, RF14, RF18)
- **GIVEN** un usuario autenticado con rol `Administrador`, `Dirección` o `Secretaría Académica` en la gestión de cuentas y roles
- **WHEN** registra una nueva cuenta con nombres y apellidos completos, un DNI de 8 dígitos no registrado y rol `Apoderado`
- **THEN** el sistema persiste la cuenta en estado `Pendiente de activación` y devuelve un código de activación de 6 caracteres
- **AND** el listado posterior incluye la cuenta sin mostrar el código
- **AND** se registra un evento de tipo `Cuenta` (`—` → `Creada`) con el nombre y el rol del usuario autenticado y su IP

#### Scenario: Rechazo por DNI duplicado, formato inválido o intento de editar cuenta Administrador (RF04, AC04)
- **GIVEN** una petición con DNI ya existente, DNI distinto de 8 dígitos, nombre con menos de dos palabras o sobre una cuenta de rol `Administrador`
- **WHEN** el sistema valida la solicitud
- **THEN** responde en formato Problem Details:
  - `409` por DNI duplicado;
  - `422` por formato o rol inválido;
  - `403` al intentar modificar una cuenta `Administrador`.

#### Scenario: Secretaría Académica no gestiona cuentas de Administrador ni de Dirección (RF14)
- **GIVEN** un usuario autenticado con rol `Secretaría Académica`
- **WHEN** intenta crear una cuenta de rol `Dirección`, editar una cuenta de `Dirección` o cambiar una cuenta `Docente` a rol `Dirección`
- **THEN** el sistema responde `403` en formato Problem Details sin modificar ninguna cuenta ni registrar auditoría

### Requirement: Restablecimiento de contraseña y bloqueo o desbloqueo de cuentas (RF14, RF18, AC04)
El sistema SHALL permitir exclusivamente al `Administrador` restablecer la contraseña o regenerar el código de activación de cuentas no administradoras. El restablecimiento devuelve un nuevo código de 6 caracteres, deja la cuenta en `Pendiente de activación` e invalida sus sesiones abiertas.

`Administrador`, `Dirección` y `Secretaría Académica` (esta última solo sobre los roles que puede gestionar) SHALL poder bloquear o desbloquear cuentas no administradoras:
- el bloqueo invalida las sesiones abiertas;
- el desbloqueo devuelve la cuenta a `Activa` si tiene contraseña, o a `Pendiente de activación` si no la tiene.

Cada operación deja constancia en la bitácora de auditoría con el usuario real.

#### Scenario: Restablecimiento de contraseña y desbloqueo con registro en auditoría (RF14, RF18)
- **GIVEN** una cuenta de apoderado con contraseña se encuentra `Bloqueada` o `Activa`
- **WHEN** el Administrador ejecuta `Desbloquear` o `Restablecer contraseña`
- **THEN** el sistema actualiza el estado de la cuenta, generando un nuevo código de 6 caracteres al restablecer
- **AND** registra el evento en auditoría con los valores antes y después, el usuario y el rol del Administrador

#### Scenario: El bloqueo cierra las sesiones abiertas de la cuenta
- **GIVEN** un apoderado con sesión activa
- **WHEN** el Administrador bloquea su cuenta
- **THEN** la siguiente consulta de sesión del apoderado responde `401`

#### Scenario: Rechazo de operaciones de cuentas para roles no autorizados (RF14, AC04)
- **GIVEN** un usuario autenticado con rol `Docente`, `Auxiliar`, `Apoderado` o `Estudiante`, o un usuario de `Dirección` o `Secretaría Académica` que intenta restablecer una contraseña
- **WHEN** intenta la operación no permitida para su rol
- **THEN** el sistema deniega la operación con estado HTTP `403` en formato Problem Details sin alterar ninguna cuenta

#### Scenario: Petición sin sesión aunque envíe un header de rol
- **GIVEN** una petición sin cookie de sesión que envía el header `X-Rol-Usuario: Administrador`
- **WHEN** consulta `GET /api/v1/personas/cuentas`
- **THEN** el sistema responde `401` en formato Problem Details
