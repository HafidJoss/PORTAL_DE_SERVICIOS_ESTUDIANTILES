# Spec Delta

## ADDED Requirements

### Requirement: Carga idempotente de datos de referencia oficiales del CNEB (RF03, ADR-001, ADR-010)
El esquema SHALL incluir, mediante migraciones versionadas, el catálogo oficial del Currículo Nacional (áreas por nivel, competencias con código, capacidades y competencias transversales) con claves únicas que identifiquen cada elemento. La carga MUST ser idempotente, conservar datos previos y revertirse sin borrar lo que ya está referenciado.

#### Scenario: Base limpia recibe el catálogo oficial completo
- **GIVEN** una instancia limpia de PostgreSQL 16
- **WHEN** se aplican todas las migraciones hasta el último estado
- **THEN** existen las áreas curriculares oficiales de `primaria` y `secundaria`, cada una con sus competencias y capacidades en orden, y las competencias transversales sin área
- **AND** todas las áreas quedan activas
- **AND** la verificación de desfases entre modelos y migraciones termina sin diferencias

#### Scenario: La carga no duplica elementos ya existentes
- **GIVEN** una base que ya contiene parte del catálogo, por ejemplo el área `Matemática` de `secundaria` con algunas competencias, creada por la semilla de desarrollo
- **WHEN** se aplica la migración de datos del catálogo
- **THEN** cada área, competencia y capacidad queda una sola vez, identificada por su nivel y nombre, su código o su competencia y nombre respectivamente
- **AND** los identificadores de los elementos existentes se conservan, de modo que asignaciones, actividades y niveles que los referencian siguen siendo válidos

#### Scenario: Claves únicas impiden duplicados del catálogo
- **GIVEN** el catálogo oficial ya cargado
- **WHEN** se intenta insertar una segunda competencia con el mismo código en la misma área, una segunda competencia transversal con el mismo código o una segunda capacidad con el mismo nombre en la misma competencia
- **THEN** la base de datos MUST rechazar la inserción por violación de clave única

#### Scenario: Reversión de la carga sin romper referencias
- **GIVEN** el catálogo oficial cargado y al menos una competencia referenciada por una actividad o un nivel de trimestre
- **WHEN** se revierte la migración de datos del catálogo
- **THEN** la reversión elimina solo los elementos del catálogo que no están referenciados y conserva los referenciados, sin violar llaves foráneas

### Requirement: Estado activo de las áreas curriculares (RF03, ADR-010)
La tabla de asignaturas SHALL registrar si cada área curricular está activa, con valor por defecto activo para todas las áreas existentes y nuevas, de modo que desactivar un área no borre ni altere sus competencias, capacidades ni registros históricos.

#### Scenario: Migración agrega el estado activo sin perder datos
- **GIVEN** una base con asignaturas, asignaciones docentes y actividades ya registradas
- **WHEN** se aplica la migración que agrega el estado activo
- **THEN** todas las asignaturas existentes quedan activas y sus registros relacionados permanecen intactos
- **AND** la reversión de esa migración elimina el estado activo sin afectar las asignaturas
