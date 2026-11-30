# base-de-datos Specification

## Purpose
Establecer el estándar de nomenclatura física camelCase en PostgreSQL 16+ (ADR-010), la propiedad modular y privacidad UUID de las 32 entidades del MVP (ADR-008, DA02), el bloqueo optimista e índices de lectura sin caché (ADR-006), la inmutabilidad append-only de la bitácora (ADR-005) y el ciclo de vida Code-First de migraciones reproducibles con Alembic.

## Requirements

### Requirement: Estandarización de nomenclatura física en camelCase (DA04, ADR-008, ADR-010)

El esquema relacional del portal SHALL aplicar `camelCase` físico estricto en español (sin tildes ni `ñ`) para todas las tablas en singular, columnas, restricciones (`pk*`, `fk*`, `uq*`, `ck*`), índices (`ix*`) y tipos enumerados (`enum*`, con valores también en `camelCase`), manteniendo una única convención verificable de forma automatizada.

#### Scenario: Registro válido de entidades y atributos en camelCase
- **GIVEN** el catálogo relacional del MVP conformado por las 32 entidades de los 9 módulos activos
- **WHEN** se inspecciona el esquema físico generado para la base de datos
- **THEN** todas las tablas están en singular y `camelCase` (por ejemplo, `anioLectivo`, `nivelTrimestre`, `registroAsistencia`, `eventoAuditoria`)
- **AND** todas las columnas usan `camelCase` sin guiones bajos, con `id` para claves primarias y sufijo `Id` para claves foráneas
- **AND** todas las restricciones e índices siguen los prefijos `pk`, `fk`, `uq`, `ck` e `ix` en `camelCase` y no superan 63 caracteres

#### Scenario: Rechazo automatizado de nombres fuera del estándar
- **GIVEN** una entidad nueva agregada al esquema con nombre en plural, con guiones bajos (`snake_case`) o con caracteres no ASCII
- **WHEN** se ejecuta la validación automatizada de nomenclatura del esquema
- **THEN** la validación MUST fallar reportando exactamente la tabla, columna o restricción que incumple el estándar

---

### Requirement: Privacidad de identificadores y propiedad modular de entidades (DA02, ADR-008)

Cada tabla del MVP SHALL pertenecer a un único módulo propietario (`identidad`, `personas`, `institucion`, `matriculas`, `evaluacion`, `asistencia`, `reportes`, `seguimiento` o `auditoria`) y utilizar identificadores `UUID` no secuenciales como clave primaria para proteger datos de menores (Ley N.º 29733), incluyendo la bandeja operativa `solicitudOperativa` en `institucion`.

#### Scenario: Claves primarias UUID y separación de propiedad por módulo
- **GIVEN** las 32 entidades del esquema inicial del MVP
- **WHEN** se audita la definición de claves primarias y la pertenencia modular
- **THEN** todas las entidades poseen clave primaria `id` de tipo `UUID`
- **AND** cada módulo registra exactamente sus entidades (`identidad` 3, `personas` 4, `institucion` 8, `matriculas` 1, `evaluacion` 10, `asistencia` 2, `reportes` 2, `seguimiento` 1, `auditoria` 1)
- **AND** el módulo `seguimiento` posee únicamente la entidad `ultimaVisita` sin duplicar tablas de evaluación o asistencia
- **AND** ningún módulo depende de los modelos internos de otro módulo para definir sus entidades

#### Scenario: Intento de definir una clave primaria secuencial en entidad de dominio
- **GIVEN** una entidad de dominio definida con clave primaria entera autoincremental en lugar de `UUID`
- **WHEN** se ejecuta la validación automatizada del esquema
- **THEN** la validación MUST rechazar la definición señalando el incumplimiento de privacidad de identificadores

---

### Requirement: Concurrencia optimista, índices de lectura sin caché e inmutabilidad de auditoría (AC01, ADR-005, ADR-006, RF18)

El esquema relacional SHALL incorporar control de concurrencia optimista (`version`), índices estratégicos orientados a lecturas directas sin caché en servidor y protección append-only sobre la bitácora de auditoría.

#### Scenario: Presencia de bloqueo optimista e índices críticos de consulta
- **GIVEN** las entidades editables concurrentemente y las consultas frecuentes de seguimiento y asistencia
- **WHEN** se valida el esquema físico generado
- **THEN** las entidades `trimestre`, `resultadoActividad` y `nivelTrimestre` incluyen la columna entera `version` con valor inicial `1`
- **AND** existen índices por `(estudianteId, trimestreId)` para niveles y observaciones, por `(seccionId, trimestreId, estado)` para actividades y por `(estudianteId, fecha)` y `(seccionId, fecha)` para asistencia
- **AND** existe un índice parcial sobre `matricula` para consultas del pool sin sección (`seccionId IS NULL`)

#### Scenario: Estructura de la bitácora de auditoría
- **GIVEN** la entidad `eventoAuditoria` definida en el esquema
- **WHEN** se verifican sus atributos
- **THEN** `eventoAuditoria` registra fecha y hora con zona horaria (`ocurridoEn`), snapshot del usuario y rol, entidad afectada, valores anterior y nuevo en formato estructurado e `ipOrigen`
- **AND** `eventoAuditoria` no tiene columna de última actualización

#### Scenario: El rol operativo no puede alterar la bitácora
- **GIVEN** la base de datos migrada al último estado con el rol operativo de la aplicación existente
- **WHEN** se consultan los privilegios del rol operativo sobre `eventoAuditoria`
- **THEN** el rol operativo MUST tener permisos `INSERT` y `SELECT`
- **AND** el rol operativo MUST carecer de permisos `UPDATE` y `DELETE`

---

### Requirement: Ciclo de vida Code-First de migraciones y sincronización por rama (ADR-001, AC02, RC04)

El esquema de base de datos SHALL evolucionar exclusivamente desde el código mediante migraciones versionadas reproducibles, con soporte de aplicación hacia adelante (`upgrade`), reversión limpia (`downgrade`) al cambiar de rama y detección automática de desfases (`drift`) entre modelos y migraciones.

#### Scenario: Aplicación y reversión completa del esquema inicial
- **GIVEN** una instancia limpia de PostgreSQL 16
- **WHEN** se ejecuta la actualización al último estado de migraciones (`upgrade`), se verifica ausencia de desfases (`check`), se revierte a la base (`downgrade`) y se vuelve a aplicar (`upgrade`)
- **THEN** las 32 tablas se crean preservando los identificadores exactos en `camelCase` y la extensión `pgcrypto` queda disponible
- **AND** la verificación de desfases termina sin diferencias pendientes
- **AND** la reversión elimina limpiamente las tablas y los tipos enumerados sin dejar objetos huérfanos

#### Scenario: Detección de cambio en modelos sin migración generada
- **GIVEN** una modificación en un modelo del código que aún no cuenta con su archivo de migración versionada
- **WHEN** se ejecuta la verificación de desfases contra la base de datos actualizada
- **THEN** la verificación MUST retornar código de error indicando qué tablas o columnas faltan migrar
