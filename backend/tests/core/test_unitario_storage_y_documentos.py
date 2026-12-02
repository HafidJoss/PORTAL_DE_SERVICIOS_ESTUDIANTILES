# Spec: reportes · Requirement: Generación asíncrona e idempotente de libretas PDF en Cloud Storage privado (RF15, RF27, RF28, RF30, ADR-002, ADR-003, ADR-009)  # noqa: E501
# Spec: reportes · Requirement: Exportación de calificaciones SIAGIE y actas según alcance del rol (RF16, RC06, AC04, RF29)  # noqa: E501
"""Pruebas unitarias de los adaptadores core: storage, pdf, excel (RC06) y tareas (ADR-002, ADR-003)."""

import io
import uuid
import zipfile
from datetime import UTC, datetime

import pytest

from app.core.config import Configuracion
from app.core.excel import FilaEstudianteExcel, generar_acta_excel, generar_excel_siagie
from app.core.pdf import DatosLibretaPdf, renderizar_acta_pdf, renderizar_libreta_pdf
from app.core.storage import TTL_URL_FIRMADA_SEGUNDOS, AlmacenamientoGCS, AlmacenamientoLocal
from app.core.tareas import EncoladorLocal, ErrorAutenticacionTarea, verificar_token_tarea_interna


def test_configuracion_carga_valores_por_defecto_de_storage_y_tareas():
    cfg = Configuracion()
    assert cfg.storage_modo == "local"
    assert cfg.tareas_modo == "local"
    assert cfg.tareas_secret_local


def test_almacenamiento_local_guarda_lee_y_firma_url_con_ttl_900_segundos(tmp_path):
    storage = AlmacenamientoLocal(directorio_base=tmp_path, secreto_firma="secreto-pruebas-900")
    ruta = f"libretas/{uuid.uuid4()}.pdf"
    contenido = b"%PDF-1.4 contenido de prueba"

    guardada = storage.guardar_bytes(ruta, contenido, content_type="application/pdf")
    assert guardada == ruta
    assert storage.leer_bytes_local(ruta) == contenido

    firmada = storage.generar_url_firmada(ruta, nombre_descarga="libreta_t1.pdf", ttl_segundos=TTL_URL_FIRMADA_SEGUNDOS)
    assert firmada.expira_en_segundos == 900
    assert "firma=" in firmada.url
    assert "exp=" in firmada.url
    assert storage.verificar_url_firmada(ruta, exp=firmada.expira_unix, firma=firmada.firma) is True
    assert storage.verificar_url_firmada(ruta, exp=firmada.expira_unix, firma="firma-alterada") is False


def test_renderizador_pdf_produce_cabecera_pdf_valida_para_libreta_y_acta():
    datos = DatosLibretaPdf(
        institucion="I.E. Emblemática Mariscal Cáceres",
        estudiante_nombre="Luis Ángel Quispe Huamán",
        codigo_siagie="05123487210042",
        grado_seccion="3.° B",
        trimestre_nombre="I Trimestre 2026",
        areas=(("Matemática", "Resuelve problemas de cantidad", "A", "Buen desempeño."),),
        transversales=(("Entornos virtuales TIC", "AD"),),
        asistencia_resumen="96% (1 tardanza, 0 faltas)",
        situacion_final="PRO",
    )
    pdf_libreta = renderizar_libreta_pdf(datos)
    assert pdf_libreta.startswith(b"%PDF")
    assert b"%%EOF" in pdf_libreta

    pdf_acta = renderizar_acta_pdf(
        institucion="I.E. Emblemática Mariscal Cáceres",
        seccion="3.° B",
        trimestre="III Trimestre 2026",
        filas=(("05123487210042", "Luis Ángel Quispe Huamán", "Matemática", "A"),),
    )
    assert pdf_acta.startswith(b"%PDF")
    assert b"%%EOF" in pdf_acta


def test_generador_excel_aislado_rc06_produce_xlsx_valido_verificable():
    filas = [
        FilaEstudianteExcel(
            codigo_siagie="05123487210042",
            estudiante="Luis Ángel Quispe Huamán",
            area="Matemática",
            competencia="Resuelve problemas de cantidad",
            nivel="A",
            conclusion="Logro esperado.",
        ),
    ]
    xlsx_siagie = generar_excel_siagie(seccion="3.° B", trimestre="I Trimestre 2026", filas=filas)
    with zipfile.ZipFile(io.BytesIO(xlsx_siagie)) as zf:
        nombres = set(zf.namelist())
        assert "[Content_Types].xml" in nombres
        assert "xl/workbook.xml" in nombres
        contenido_hoja = "".join(zf.read(n).decode("utf-8", errors="ignore") for n in nombres if n.startswith("xl/"))
        assert "05123487210042" in contenido_hoja

    xlsx_acta = generar_acta_excel(seccion="3.° B", trimestre="I Trimestre 2026", filas=filas)
    assert zipfile.is_zipfile(io.BytesIO(xlsx_acta))


def test_encolador_local_es_idempotente_y_verifica_token_interno_y_oidc():
    encolador = EncoladorLocal()
    t_id, s_id = uuid.uuid4(), uuid.uuid4()
    clave = f"libreta:{t_id}:{s_id}:v1"

    p1 = encolador.encolar_lote_libretas(trimestre_id=t_id, seccion_id=s_id, clave_idempotencia=clave)
    p2 = encolador.encolar_lote_libretas(trimestre_id=t_id, seccion_id=s_id, clave_idempotencia=clave)
    assert p1.clave_idempotencia == p2.clave_idempotencia
    assert len(encolador.pendientes) == 1

    cfg_local = Configuracion(tareas_modo="local", tareas_secret_local="secreto-local-123")
    verificar_token_tarea_interna("Bearer secreto-local-123", configuracion=cfg_local)
    with pytest.raises(ErrorAutenticacionTarea):
        verificar_token_tarea_interna("Bearer incorrecto", configuracion=cfg_local)
    with pytest.raises(ErrorAutenticacionTarea):
        verificar_token_tarea_interna(None, configuracion=cfg_local)

    cfg_cloud = Configuracion(
        tareas_modo="cloud_tasks",
        tareas_oidc_audience="https://portal.mariscalcaceres.edu.pe",
        tareas_oidc_service_account="tasks-sa@portal.iam.gserviceaccount.com",
    )
    verificar_token_tarea_interna(
        "Bearer token-oidc-valido",
        configuracion=cfg_cloud,
        verificador_oidc=lambda tok, aud: {
            "iss": "https://accounts.google.com",
            "aud": aud,
            "email": "tasks-sa@portal.iam.gserviceaccount.com",
            "exp": int(datetime.now(UTC).timestamp()) + 300,
        },
    )
    with pytest.raises(ErrorAutenticacionTarea):
        verificar_token_tarea_interna(
            "Bearer token-oidc-malo",
            configuracion=cfg_cloud,
            verificador_oidc=lambda tok, aud: {"iss": "https://otro.ejemplo", "aud": aud},
        )


class _BlobFalso:
    def __init__(self) -> None:
        self.argumentos_firma: dict = {}

    def generate_signed_url(self, **kwargs):
        self.argumentos_firma = kwargs
        return "https://storage.googleapis.com/bucket/objeto?X-Goog-Signature=abc"


class _BucketFalso:
    def __init__(self) -> None:
        self.blob_creado = _BlobFalso()

    def blob(self, ruta_objeto: str) -> _BlobFalso:
        return self.blob_creado


class _CredencialesCloudRunFalsas:
    """Credenciales del metadata server: sin clave privada, solo token de acceso."""

    service_account_email = "portal-api@portal-mariscal-prod.iam.gserviceaccount.com"

    def __init__(self) -> None:
        self.token = None

    def refresh(self, request) -> None:
        self.token = "token-acceso-falso"


def test_almacenamiento_gcs_firma_via_iam_cuando_las_credenciales_no_tienen_clave_privada():
    bucket = _BucketFalso()
    credenciales = _CredencialesCloudRunFalsas()
    storage = AlmacenamientoGCS(bucket="portal-documentos", proveedor_credenciales=lambda: credenciales)
    storage._obtener_bucket = lambda: bucket  # type: ignore[method-assign]

    firmada = storage.generar_url_firmada("libretas/abc.pdf", nombre_descarga="libreta_t1.pdf")

    argumentos = bucket.blob_creado.argumentos_firma
    assert argumentos["service_account_email"] == credenciales.service_account_email
    assert argumentos["access_token"] == "token-acceso-falso"
    assert argumentos["version"] == "v4"
    assert firmada.expira_en_segundos == TTL_URL_FIRMADA_SEGUNDOS


def test_almacenamiento_gcs_firma_localmente_cuando_las_credenciales_tienen_clave_privada():
    from google.auth.credentials import Signing

    class _CredencialesConClave(Signing):
        def sign_bytes(self, message):
            return b"firma"

        @property
        def signer_email(self):
            return "cuenta@ejemplo.iam.gserviceaccount.com"

        @property
        def signer(self):
            return None

    bucket = _BucketFalso()
    storage = AlmacenamientoGCS(bucket="portal-documentos", proveedor_credenciales=_CredencialesConClave)
    storage._obtener_bucket = lambda: bucket  # type: ignore[method-assign]

    storage.generar_url_firmada("libretas/abc.pdf", nombre_descarga="libreta_t1.pdf")

    argumentos = bucket.blob_creado.argumentos_firma
    assert "service_account_email" not in argumentos
    assert "access_token" not in argumentos
