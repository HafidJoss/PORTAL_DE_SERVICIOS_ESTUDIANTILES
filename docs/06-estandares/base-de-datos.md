# Estándar de Base de Datos

> **Proyecto:** Portal de Servicios Estudiantiles · **Alcance:** PostgreSQL 16+, modelos SQLAlchemy 2.0 y migraciones Alembic
> **Estado:** vigente · **Versión:** 1.0 · **Decisión:** [ADR-010](../01-analisis-de-sistema/07-Decisiones-arquitectonicas.md)

---

## 1. Propósito

Fijar cómo se nombran, crean y evolucionan los objetos de la base de datos para que el esquema sea uno solo, coherente con el resto del repositorio y verificable de forma automática. El modelo de datos vigente está en [04-modelo-de-datos.md](../03-diseno-de-software/04-modelo-de-datos.md).

---

## 2. Nomenclatura física `camelCase`

Todos los identificadores van en **`camelCase` español, sin tildes ni `ñ`** (`anio`, no `año`), con un máximo de **63 caracteres** (límite de PostgreSQL).

| Objeto | Regla | Ejemplos válidos | Evitar |
|---|---|---|---|
| Tabla | Sustantivo en singular | `anioLectivo`, `nivelTrimestre`, `eventoAuditoria` | `aniosLectivos`, `nivel_trimestre`, `Año` |
| Columna | `camelCase` | `fechaInicio`, `ocurridoEn`, `versionSesion` | `fecha_inicio`, `FechaInicio` |
| Clave primaria | Siempre `id` de tipo `UUID` | `id` | `usuarioId` como PK, `serial`, `bigint` |
| Clave foránea | `<entidad>Id`, o `<rol>Id` cuando hay varias hacia la misma tabla | `estudianteId`, `titularId`, `suplenteId` | `id_estudiante`, `estudiante` |
| Booleano | Prefijo `es`, o participio | `esTransversal`, `atendida`, `reabierto` | `flagTransversal` |
| Fecha y hora | Sufijo `En` (`timestamptz`); `fecha*` para `date` | `creadoEn`, `publicadaEn`, `fecha` | `created_at` |
| Tipo enumerado | `enum<Nombre>`; valores en `camelCase` ASCII | `enumEstadoTrimestre` = `aperturado`, `enEvaluacion`, `cierrePreliminar`, `cerrado` | `'En Evaluación'`, `EN_EVALUACION` |
| Clave primaria (restricción) | `pk<Tabla>` | `pkUsuario` | `usuario_pkey` |
| Clave foránea (restricción) | `fk<Tabla><Columnas>` | `fkMatriculaSeccionId` | `matricula_seccion_id_fkey` |
| Única | `uq<Tabla><Columnas>` | `uqSeccionAnioLectivoIdNivelGradoLetra` | `seccion_key` |
| Check | `ck<Tabla><Regla>` | `ckTrimestreNumeroRango` | `trimestre_check` |
| Índice | `ix<Contexto><Columnas>` | `ixAsistenciaEstudianteFecha`, `ixMatriculaPool` | `idx_asistencia` |

Las restricciones se nombran solas: `backend/app/core/database.py` define la `naming_convention` de `Base.metadata`. En un `CheckConstraint` solo se escribe la regla en `PascalCase` (`name="NumeroRango"`). Los índices estratégicos llevan un nombre explícito.

La única excepción es la tabla técnica `alembic_version`, que crea Alembic.

### 2.1 Comillas dobles en SQL manual

PostgreSQL pasa a minúsculas los identificadores sin comillas. SQLAlchemy y Alembic entrecomillan solos, pero **todo SQL escrito a mano** (psql, DBeaver, scripts, permisos) debe usar comillas dobles:

```sql
-- Correcto
SELECT "estudianteId", "nivel" FROM "nivelTrimestre" WHERE "trimestreId" = :trimestre;
GRANT SELECT, INSERT ON "eventoAuditoria" TO "portalApp";

-- Falla: busca la tabla nivel_trimestre → "niveltrimestre"
SELECT estudianteId FROM nivelTrimestre;
```

---

## 3. Modelos SQLAlchemy 2.0

- Cada módulo declara sus tablas en `backend/app/modules/<modulo>/models.py`, heredando de `Base` (`app.core.database`).
- **Los atributos replican el nombre de la columna** (`estudianteId: Mapped[uuid.UUID]`). Es una excepción a PEP 8 limitada a `models.py`. Los `repository.py` traducen a los esquemas Pydantic en `snake_case`, porque el backend nunca devuelve modelos.
- Mixins comunes: `ConId` (`id` UUID con `gen_random_uuid()` en el servidor y `uuid.uuid4` en Python) y `ConMarcasTiempo` (`creadoEn` y `actualizadoEn`, ambos `timestamptz`).
- **Fronteras (`ADR-008`):** un `models.py` nunca importa el de otro módulo. Las FK entre módulos se declaran por nombre de tabla (`ForeignKey("estudiante.id")`). import-linter lo verifica con un contrato `independence`. Los enums que usa más de un módulo viven en `app/core/tipos_bd.py`.
- Solo `app/core/modelos_registro.py` importa todos los `models.py`, para Alembic y las pruebas.
- La convención se valida sin BD con `app/core/nomenclatura_bd.py` (`validar_metadata`) en `tests/core/test_unitario_nomenclatura_modelos.py`.

### 3.1 Concurrencia, índices y auditoría

- **Bloqueo optimista:** la columna entera `version` (inicial `1`) existe solo en las tablas editadas a la vez por varias personas: `trimestre`, `resultadoActividad` y `nivelTrimestre`. El `repository` actualiza con `WHERE "version" = :leida` e incrementa la versión. Otros contadores no se llaman `version` (`numeroVersion`, `versionSesion`).
- **Índices (`ADR-006`):** cada lectura frecuente de `seguimiento`, `asistencia` y `matriculas` tiene su índice compuesto (estudiante, trimestre, fecha o estado). En PostgreSQL las FK no crean índice solas: se indexan las que se usan para filtrar.
- **Bitácora append-only (`ADR-005`):** `eventoAuditoria` solo admite `INSERT` y `SELECT` para el rol de la aplicación.

---

## 4. Roles y permisos

| Rol | Uso | Permisos |
|---|---|---|
| `portalMigrador` | Ejecuta Alembic (`DATABASE_URL`) y es dueño de las tablas | DDL completo sobre el esquema |
| `portalApp` | Conexión de la API en Cloud Run (`DATABASE_URL_APP`) | `SELECT, INSERT, UPDATE, DELETE` en las tablas; **sin** `UPDATE, DELETE, TRUNCATE` sobre `"eventoAuditoria"` y sin acceso a `alembic_version` |

Si el rol `portalApp` existe, la migración inicial aplica los permisos. Las tablas nuevas de migraciones posteriores deben otorgar sus permisos de la misma forma. En local, `docker-compose.yml` crea ambos roles.

---

## 5. Migraciones Code-First

El esquema **solo** cambia desde el código: se modifica `models.py`, se genera la migración, se revisa y se aplica. Nunca se altera la base a mano.

1. Se cambia el modelo y su prueba unitaria.
2. `.\scripts\bd.ps1 crear "agregar_columna_x"`, que ejecuta `alembic revision --autogenerate`.
3. Se revisa el archivo generado en `backend/migrations/versions/` (`AAAAMMDD_<rev>_<slug>.py`). Se completa lo que autogenerate no detecta: permisos, extensiones, borrado de tipos `enum*` en `downgrade()` y datos semilla. `downgrade()` debe dejar la base exactamente como estaba.
4. `.\scripts\bd.ps1 actualizar` y `.\scripts\bd.ps1 verificar` (`alembic check` debe terminar sin diferencias).
5. Se ejecuta `pytest`: la prueba de integración recorre `upgrade` → `check` → `downgrade` → `upgrade` sobre PostgreSQL 16 en testcontainers.

### 5.1 Cambio de rama

| Situación | Comando |
|---|---|
| Ver en qué revisión está la base y cuáles son las cabezas | `.\scripts\bd.ps1 estado` |
| Antes de cambiar a una rama que no tiene tus migraciones | `.\scripts\bd.ps1 retroceder <rev-comun>` y después `git switch` |
| Al llegar a una rama con migraciones nuevas | `.\scripts\bd.ps1 actualizar` |
| Dos ramas crearon revisiones en paralelo (varias cabezas) | `.\scripts\bd.ps1 unificar` antes de integrar en `dev` |
| Comprobar que modelos y migraciones coinciden | `.\scripts\bd.ps1 verificar` |

### 5.2 Entorno local

```powershell
Copy-Item .env.example .env       # una vez
docker compose up -d db           # PostgreSQL 16 con los roles portalMigrador y portalApp
cd backend
.\scripts\bd.ps1 actualizar
.\scripts\bd.ps1 sembrar          # cuentas de demostración (solo bases locales)
```

La semilla es idempotente por documento. Crea:

- el aviso de privacidad `2026.1`;
- una cuenta activa por rol: Administrador `10456723`, Dirección `09871245`, Secretaría `40128833`, Docente `41257836`, Auxiliar `20045671`, Estudiantes `72458193` y `78120046`, y el Apoderado `40871256`, vinculado a ambos estudiantes. Todas usan la contraseña `SEMILLA_CONTRASENA` (por defecto `Portal2026!`);
- la cuenta pendiente `45876102`, cuyo código de activación imprime.

Se niega a ejecutarse si `DATABASE_URL` no apunta a `localhost` o `127.0.0.1`.

---

## 6. Lista de verificación

- [ ] Las tablas están en singular y todos los identificadores en `camelCase` ASCII, con 63 caracteres como máximo.
- [ ] La PK es `id` UUID y las FK siguen el patrón `<entidad>Id`.
- [ ] Ningún `models.py` importa el de otro módulo (`lint-imports` en verde).
- [ ] La migración se revisó a mano y su `downgrade()` es limpio.
- [ ] `alembic check` termina sin diferencias y `pytest` está en verde.
- [ ] El SQL manual entrecomilla los identificadores.
