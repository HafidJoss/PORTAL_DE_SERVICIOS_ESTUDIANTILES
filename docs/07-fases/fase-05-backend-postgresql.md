# Fase 5 — Backend productivo sobre PostgreSQL 16 (9 módulos MVP)

> **Proyecto:** Portal de Servicios Estudiantiles (I.E. Emblemática Mariscal Cáceres)
> **Estado:** Completada · **Fecha de cierre:** 2026-11-29 · **Rama:** `dev`

---

## 1. Resumen y alcance

Se completó la migración integral del backend desde stubs en memoria hacia persistencia real sobre **PostgreSQL 16** (SQLAlchemy 2 + Alembic) activando los **9 módulos MVP** del monolito modular (`ADR-008`), junto con los adaptadores de infraestructura en `backend/app/core/`, la matriz completa de contratos `import-linter`, el pipeline CI en GitHub Actions y el code-splitting por rol en el frontend.

### Fuera de alcance explícito
- Construcción de vistas React para los roles Auxiliar, Dirección o Secretaría Académica (corresponde a fases posteriores de frontend).
- Coordenadas definitivas de la plantilla oficial `.xlsx` del SIAGIE (bloqueo contractual `RC06`, aislado detrás del adaptador `backend/app/core/excel.py`).
- Caché en servidor con Redis / Memorystore (`ADR-006`) y reportes administrativos pospuestos (`RF17`).

---

## 2. Componentes, rutas y contratos

- **Módulos backend activos (`9/9`):** `identidad`, `personas`, `auditoria`, `institucion`, `matriculas`, `asistencia`, `evaluacion`, `reportes` y `seguimiento` con arquitectura estricta `router → schemas → dependencies → service → reglas/exceptions → repository → models`.
- **Adaptadores transversales en `backend/app/core/`:** `directorio.py`, `ocupacion.py`, `cola_tareas.py`, `storage.py` (local HMAC 900 s y GCS v4), `pdf.py` (WeasyPrint con respaldo PDF 1.4), `excel.py` (`PlantillaSiagieAdapter`, `RC06`) y `tareas.py` (encolador local y Cloud Tasks con verificación OIDC).
- **Esquema y migraciones Alembic:** revisión `0001` (esquema inicial MVP de 32 tablas) + revisión `0002` ([20261129_0002_situacion_final_manual.py](../../backend/migrations/versions/20261129_0002_situacion_final_manual.py)) agregando `esManual` y `decididaPorId` en `situacionFinal`.
- **Contrato OpenAPI vigente:** `71` rutas registradas en [backend/openapi.json](../../backend/openapi.json), incluyendo endpoints del Auxiliar (`/api/v1/asistencia/secciones/{seccion_id}/...`), concurrencia optimista y cierre orquestado (`/api/v1/evaluacion/resultados/{id}`, `/niveles/{id}`, `/trimestres/{id}/cerrar`, `/estudiantes/{id}/situacion-final`), exportación institucional (`/api/v1/reportes/institucional/...`), worker interno protegido (`/api/v1/internal/tareas/reportes/libretas-lote`) y avance por sección (`/api/v1/seguimiento/secciones/avance`).
- **Frontend:** carga diferida por rol con `React.lazy` y `Suspense` en [aplicacion.tsx](../../frontend/src/app/aplicacion.tsx) (chunk principal `248.15 kB`).
- **CI/CD:** workflow de validación continua en [.github/workflows/ci.yml](../../.github/workflows/ci.yml).

---

## 3. Trazabilidad cubierta y especificaciones archivadas

- **IDs atendidos:** `RF01`, `RF03`–`RF08`, `RF14`–`RF16`, `RF18`–`RF31`, `HU11`, `HU13`, `HU16`, `HU17`, `AC04`, `AC06`, `AC07`, `DA03`, `DA05`, `RC03`, `RC05`, `RC06`, `RC08`, `ADR-002`, `ADR-003`, `ADR-004`, `ADR-005`, `ADR-006`, `ADR-007`, `ADR-008`, `ADR-009`, `ADR-010`.
- **Cambios OpenSpec archivados en esta fase (`4` cambios):**
  - `2026-11-25-identidad-personas-sobre-postgresql`
  - `2026-11-29-auditoria-institucion-matriculas-sobre-postgresql`
  - `2026-11-29-asistencia-y-evaluacion-cneb-sobre-postgresql`
  - `2026-11-29-reportes-y-seguimiento-sobre-postgresql`
- **Especificaciones vigentes (`openspec/specs/`):** `11/11` válidas (`asistencia`, `auditoria`, `base-de-datos`, `evaluacion`, `identidad`, `institucion`, `matriculas`, `personas`, `plataforma-web`, `reportes`, `seguimiento`), todas cubiertas por pruebas.

---

## 4. Evidencia de verificación

| Comprobación | Resultado observado |
|---|---|
| `pytest backend/tests -q` | **436 passed, 73 skipped** (`0` fallos; las 73 omitidas corresponden a `@pytest.mark.integracion` con PostgreSQL/testcontainers por ausencia de Docker activo en este equipo local) |
| `lint-imports` (desde `backend/`) | **16 kept, 0 broken** (134 archivos, 559 dependencias) |
| `npm --prefix frontend run lint` | `0` errores |
| `npm --prefix frontend run test` | **55 archivos / 145 tests passed** |
| `npm --prefix frontend run build` | `✓ built`, chunk principal `248.15 kB` |
| `openspec validate --specs --strict` | **11 passed, 0 failed** (`18` cambios archivados, `0` activos sin archivar) |
| `auditar_estado_fase.py --estricto` | **0 hallazgos** en nomenclatura, fronteras, TDD, cabeceras `Spec:`, cobertura y CRLF |

---

## 5. Limitaciones conocidas y entrada a la siguiente fase

- **Entorno local sin Docker / `ruff` CLI:** las 73 pruebas `@pytest.mark.integracion` contra PostgreSQL 16 (`testcontainers`), `alembic check` y `ruff check .` requieren Docker y `ruff` instalados; quedaron automatizadas en [.github/workflows/ci.yml](../../.github/workflows/ci.yml) para ejecutarse en cada push/PR.
- **Bloqueo `RC06`:** al recibir la plantilla `.xlsx` oficial del SIAGIE de la I.E. Mariscal Cáceres, solo debe actualizarse `PlantillaSiagieAdapter` en `backend/app/core/excel.py`.
- **Próximos pasos recomendados:** implementar las pantallas React de los roles Auxiliar, Dirección y Secretaría Académica o ejecutar pruebas de integración end-to-end contra PostgreSQL 16 levantado con `docker compose`.
