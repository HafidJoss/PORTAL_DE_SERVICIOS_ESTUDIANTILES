# Spec Delta

## ADDED Requirements

### Requirement: Asistencia rotulada por su sección de origen tras un traslado interno (RF20, HU16)
La consulta mensual de asistencia de un estudiante SHALL indicar en cada registro la sección donde se tomó. El encabezado SHALL mostrar la sección vigente. Los indicadores del mes se calculan con todos los registros del estudiante, sin importar la sección.

#### Scenario: Registros anteriores al traslado conservan su sección (RF20, HU16)
- **GIVEN** `Mateo Ccori Paredes` tuvo asistencia `P` el `2026-12-16` en `3.° C` y luego fue movido a `3.° B`
- **WHEN** él o su apoderado consultan la asistencia de diciembre de 2026
- **THEN** el encabezado muestra la sección vigente `3.° B` y el registro del `2026-12-16` indica la sección `3.° C`
- **AND** los indicadores del mes cuentan ese registro como presente

#### Scenario: Sin traslado todos los registros muestran la misma sección (RF20)
- **GIVEN** un estudiante que permaneció todo el mes en `3.° B`
- **WHEN** consulta su asistencia mensual
- **THEN** todos sus registros indican la sección `3.° B`
