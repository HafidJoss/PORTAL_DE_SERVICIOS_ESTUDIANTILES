# Despliegue continuo con GitHub Actions

> **Proyecto:** Portal de Servicios Estudiantiles (I.E. Emblemática Mariscal Cáceres)
> **Estado:** Pendiente · **Registrado:** 2026-12-01 · **Origen:** paso 9 del plan de despliegue en Google Cloud

---

## 1. Por qué está pendiente

El 2026-12-01 el portal se desplegó en Google Cloud en modo de marcha blanca, siguiendo `ADR-001`, `ADR-002`, `ADR-003` y `ADR-007`. Toda la infraestructura quedó creada y verificada, pero **cada versión nueva se publica a mano**. El último paso del plan, que automatiza esa publicación, se pospuso para hacerlo con los cambios ya confirmados en el repositorio.

Mientras no exista, publicar a mano tiene estos riesgos:

- Desplegar código que no pasó el CI.
- Olvidar las migraciones antes de actualizar los servicios, y que la API falle por columnas que faltan.
- Dejar los jobs con una imagen distinta a la de los servicios.
- No saber qué commit está en producción, porque las imágenes se etiquetan a mano (`v1`, `v2`).

---

## 2. Infraestructura desplegada (no se repite)

Proyecto `portal-mariscal-prod`. Región principal `southamerica-west1` (Santiago).

| Pieza | Recurso | Notas |
|---|---|---|
| Frontend | Firebase Hosting, sitio `portal-mariscal-prod.web.app` | [firebase.json](../../firebase.json) redirige `/api/**` a `portal-api` |
| API | Cloud Run `portal-api`, cuenta `portal-api@…` | Público, de 0 a 4 instancias, 1 GiB, `PROXIES_CONFIABLES=2` |
| Tareas | Cloud Run `portal-tareas`, cuenta `portal-tareas@…` | Privado (solo OIDC), de 0 a 2 instancias, timeout de 900 s |
| Cola | Cloud Tasks `reportes` en **`southamerica-east1`** | Cloud Tasks no existe en Santiago. La cola solo guarda identificadores, sin datos personales |
| Base de datos | Cloud SQL `portal-bd`, PostgreSQL 16, `db-g1-small` | Backups diarios, PITR de 7 días, solo conexiones cifradas, IP pública sin redes autorizadas, protección contra borrado |
| Documentos | Bucket `portal-mariscal-prod-documentos` | Privado, con acceso uniforme y prevención de acceso público |
| Secretos | `secreto-jwt`, `db-url-app`, `db-url-migrador`, `bd-clave-app`, `bd-clave-migrador` | Cada cuenta de servicio lee solo los que necesita |
| Imágenes | Artifact Registry `portal` | Una sola imagen para servicios y jobs ([Dockerfile](../../backend/Dockerfile)) |
| Jobs | `migrar`, `preparar-roles`, `crear-admin` | Usan la cuenta `portal-migrador@…` |

Las variables de entorno y los secretos ya están configurados en cada servicio y se conservan al cambiar solo la imagen.

---

## 3. Procedimiento manual vigente

Hasta que exista el workflow, cada versión se publica así, desde la raíz del repositorio y con la sesión de `gcloud` y `firebase` iniciada:

```powershell
$P = "portal-mariscal-prod"; $R = "southamerica-west1"
$IMG = "$R-docker.pkg.dev/$P/portal/api:vN"   # cambiar vN por la versión nueva

# 1. Imagen (si cambió el backend)
gcloud builds submit backend --project=$P --region=$R --tag=$IMG

# 2. Migraciones, siempre antes de actualizar los servicios
gcloud run jobs update migrar --project=$P --region=$R --image=$IMG
gcloud run jobs execute migrar --project=$P --region=$R --wait

# 3. Servicios y demás jobs
gcloud run deploy portal-tareas --project=$P --region=$R --image=$IMG
gcloud run deploy portal-api --project=$P --region=$R --image=$IMG
gcloud run jobs update crear-admin --project=$P --region=$R --image=$IMG
gcloud run jobs update preparar-roles --project=$P --region=$R --image=$IMG

# 4. Frontend (si cambió)
cd frontend; npm ci; npm run build; cd ..
firebase deploy --only hosting --project $P
```

Comprobación: `https://portal-mariscal-prod.web.app/api/v1/health` debe responder `{"status":"ok"}`, y no deben aparecer errores en `gcloud logging read "severity>=ERROR" --freshness=10m`.

---

## 4. Diseño propuesto

### 4.1 Disparo

Archivo nuevo `.github/workflows/deploy.yml`, activado por `workflow_run` cuando el workflow **Integración Continua** ([ci.yml](../../.github/workflows/ci.yml)) termina con éxito en `main`. Si el CI falla, no se despliega. Así se respeta el flujo de ramas: se trabaja en `dev` y `main` es staging.

### 4.2 Autenticación sin claves (Workload Identity Federation)

- Un pool `github` con un proveedor OIDC para `token.actions.githubusercontent.com`, con la condición `assertion.repository == 'HafidJoss/PORTAL_DE_SERVICIOS_ESTUDIANTILES' && assertion.ref == 'refs/heads/main'`.
- Una cuenta de servicio `portal-deployer@…` que solo ese repositorio y esa rama pueden suplantar.
- No se guarda ninguna clave JSON en GitHub. El ID del proyecto, la región y el proveedor van como variables del repositorio.

Permisos mínimos de `portal-deployer`:

| Rol | Sobre | Para qué |
|---|---|---|
| `roles/artifactregistry.writer` | Repositorio `portal` | Subir la imagen |
| `roles/run.developer` | Proyecto | Actualizar servicios y jobs, y ejecutar `migrar` |
| `roles/iam.serviceAccountUser` | `portal-api`, `portal-tareas` y `portal-migrador` | Desplegar con esas identidades |
| `roles/firebasehosting.admin` | Proyecto | Publicar el frontend |

### 4.3 Pasos del workflow

1. Autenticarse con `google-github-actions/auth` (WIF).
2. Construir y subir la imagen etiquetada con el **hash del commit** (`api:<sha>`).
3. Actualizar el job `migrar` a esa imagen y ejecutarlo con `--wait`. Si falla, el workflow se detiene sin tocar los servicios.
4. Desplegar `portal-tareas` y luego `portal-api` con la misma imagen, y actualizar los jobs `crear-admin` y `preparar-roles`.
5. Ejecutar `npm ci && npm run build` en `frontend/` y `firebase deploy --only hosting` con las credenciales de WIF.
6. Comprobar `/api/v1/health` a través de Hosting y fallar si no responde `ok`.

### 4.4 Reversión

- **Servicios:** volver a la revisión anterior con `gcloud run services update-traffic portal-api --to-revisions=<revisión>=100`, y lo mismo para `portal-tareas`.
- **Frontend:** `firebase hosting:rollback`.
- **Base de datos:** las migraciones deben ser compatibles hacia atrás (primero agregar, después retirar), para que la versión anterior siga funcionando con el esquema nuevo. Si una migración no se puede revertir, se recurre al PITR de Cloud SQL.

---

## 5. Criterios para darlo por completado

- [ ] Pool, proveedor y cuenta `portal-deployer` creados con los permisos de §4.2 y nada más.
- [ ] Variables del repositorio configuradas, sin secretos en GitHub.
- [ ] `deploy.yml` se ejecuta solo después de un CI exitoso en `main`.
- [ ] Un merge de prueba a `main` despliega la imagen `api:<sha>` en los dos servicios y en los jobs.
- [ ] Una migración fallida detiene el despliegue sin cambiar los servicios.
- [ ] La comprobación de salud a través de Hosting forma parte del workflow.
- [ ] Se probó la reversión de `portal-api` a la revisión anterior.
- [ ] Este documento se marca como **Completado** en el [índice](README.md).

---

## 6. Ajustes relacionados que también quedan pendientes

- [.env.example](../../.env.example) todavía indica la cola en `southamerica-east1` con el proyecto `portal-dev` y `PROXIES_CONFIABLES=1`. En producción, detrás de Firebase Hosting, el valor correcto es `2` (verificado el 2026-12-01: con `1` se registraba una IP de Google).
- El diagrama de contenedores ([02-nivel2-contenedores.md](../04-modelo-c4/02-nivel2-contenedores.md)) no muestra la cola en `southamerica-east1` ni cómo se accede a Cloud SQL (IP pública sin redes autorizadas, conexión solo con el conector de Cloud Run e IAM).
- **Requisito previo: el CI de `dev` está en rojo.** Desde al menos 2026-11-30 falla el paso *Ejecutar linter Ruff* del backend (`ruff check .` reporta 212 errores en el repositorio) y el paso *Verificar contrato OpenAPI actualizado* del job de gobernanza. Como el backend se detiene en Ruff, pytest no llega a ejecutarse en el CI. Mientras el CI no pase, el workflow de §4.1 nunca desplegaría.
- 5 pruebas del backend en `identidad` e `institucion` fallan en local (año lectivo no configurado en sus fixtures) y ya fallaban antes del despliegue. Hay que confirmar si también fallan en el CI una vez corregido Ruff.
