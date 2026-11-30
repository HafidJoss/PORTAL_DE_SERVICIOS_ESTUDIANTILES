# Documentación de Cierre por Fases

Esta carpeta conserva el registro oficial del cierre técnico y funcional de cada fase del **Portal de Servicios Estudiantiles** (I.E. Emblemática Mariscal Cáceres).

## Regla de flujo de trabajo

Siempre que concluya una fase del proyecto (tras ejecutar `/opsx:archive` y verificar pruebas, lint y compilación), activa la skill **`cierre-fase-tdd`** (en **Modo Cierre completo** o **Modo Diagnóstico** previo) para auditar el cumplimiento TDD/arquitectónico y documentar el cierre en:

1. El documento de la fase: `docs/07-fases/fase-NN-<nombre>.md`.
2. La tabla índice en este archivo (`docs/07-fases/README.md`).

### Contenido mínimo de cada documento de cierre (`fase-NN-<nombre>.md`)

- **Resumen y alcance**: objetivo de la fase y qué quedó explícitamente fuera de alcance.
- **Componentes, rutas y contratos**: inventario de módulos frontend/backend y endpoints involucrados.
- **Trazabilidad cubierta**: IDs atendidos (`HU`, `RF`, `AC`, `RC`, `ADR`) y especificaciones archivadas en `openspec/specs/`.
- **Evidencia de verificación**: comandos ejecutados y resultados de pruebas (`vitest`, `pytest`, `eslint`, compilación y recorrido integral).
- **Limitaciones conocidas y entrada a la siguiente fase**: condiciones heredadas y próximos pasos recomendados.

---

## Índice de fases

| Fase | Documento | Estado | Resumen |
|---|---|---|---|
| Fase 1 | [fase-01-estudiante-v2-frontend.md](fase-01-estudiante-v2-frontend.md) | Completada | Frontend completo del rol Estudiante v2 + API contractual stub OpenAPI |
| Fase 2 | [fase-02-docente-frontend.md](fase-02-docente-frontend.md) | Completada | Frontend completo del rol Docente (inicio, secciones en 6 pestañas, Nota del día, cierre CNEB, mensajes y SIAGIE) + API contractual OpenAPI |
| Fase 3 | [fase-03-apoderado-frontend.md](fase-03-apoderado-frontend.md) | Completada | Frontend completo del rol Apoderado / Portal de Familias multi-hijo (selector contextual, bandeja familiar, vistas académicas, asistencia y justificaciones escritas) + API contractual OpenAPI |
| Fase 4 | [fase-04-administrador-frontend.md](fase-04-administrador-frontend.md) | Completada | Frontend completo del rol Administrador (inicio operativo, trimestres con reapertura UGEL, catálogo escolar en 3 pestañas, nómina/matrículas, cuentas/roles y bitácora CSV) activando los 9 módulos MVP + API contractual OpenAPI (`59` rutas) |
| Fase 5 | [fase-05-backend-postgresql.md](fase-05-backend-postgresql.md) | Completada | Backend productivo sobre PostgreSQL 16 en los 9 módulos MVP (`ADR-008`), motor CNEB Strategy, bloqueo optimista, auditoría atómica, adaptadores `core/` (`ADR-002`, `ADR-003`, `RC06`), `16` contratos `import-linter`, CI GitHub Actions y `71` rutas OpenAPI |
