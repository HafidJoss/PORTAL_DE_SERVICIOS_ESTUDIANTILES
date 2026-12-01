# Trabajo pendiente

Esta carpeta registra trabajo acordado que todavía no se ha hecho: qué falta, por qué se pospuso y qué se necesita para retomarlo. Cuando un pendiente se completa, se marca como **Completado** en la tabla y su cierre se documenta donde corresponda (por ejemplo, en `docs/07-fases/`).

## Índice

| Pendiente | Documento | Estado | Resumen |
|---|---|---|---|
| Despliegue continuo | [despliegue-continuo.md](despliegue-continuo.md) | Pendiente | Automatizar con GitHub Actions el build, las migraciones y el despliegue a Google Cloud en cada merge a `main` (paso 9 del plan de despliegue). |
| Datos institucionales iniciales | Sin documento | Pendiente | La API no tiene endpoints para crear el año lectivo, los trimestres ni el catálogo CNEB. Sin ellos, en producción no se pueden crear secciones ni matricular. Se pospuso durante la marcha blanca (2026-12-01) para implementarlo como funcionalidad del administrador. |
