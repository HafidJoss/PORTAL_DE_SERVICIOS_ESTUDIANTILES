# Spec Delta

## ADDED Requirements

### Requirement: Acceso del estudiante retirado o trasladado a su historial (RF04, RF21, DA05)
Un estudiante cuya matrícula del año vigente está en estado `Retirado` o `Trasladado` SHALL conservar acceso de solo lectura a los cursos, calificaciones publicadas y asistencia de la sección en la que estuvo, con su estado escolar visible. No SHALL recibir pendientes nuevos de esa sección. Lo mismo aplica a su apoderado.

#### Scenario: Estudiante retirado ve su historial con el estado visible (RF04, RF21)
- **GIVEN** `Mateo Ccori Paredes` estuvo en `3.° C`, tiene calificaciones publicadas y su matrícula pasó a `Retirado`
- **WHEN** consulta sus cursos y su inicio
- **THEN** la respuesta muestra `3.° C` como su sección, indica el estado escolar `Retirado` y lista sus calificaciones publicadas, sin pendientes

#### Scenario: Actividades publicadas después del retiro no le llegan como pendientes (RF04)
- **GIVEN** `Mateo Ccori Paredes` está `Retirado` de `3.° C`
- **WHEN** un docente publica un trabajo nuevo en `3.° C`
- **THEN** ese trabajo no aparece en los pendientes ni en las novedades de Mateo ni de su apoderado

#### Scenario: Estudiante sin sección no ve cursos de secciones ajenas (DA05)
- **GIVEN** un estudiante devuelto al pool `Sin sección` que nunca tuvo calificaciones en otra sección del año vigente
- **WHEN** consulta sus cursos
- **THEN** la respuesta indica que aún no tiene sección asignada y no lista cursos
