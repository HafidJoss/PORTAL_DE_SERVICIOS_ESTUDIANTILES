"""Adaptador de generación Excel (.xlsx) aislado tras el bloqueo contractual RC06 (RF16).

El mapeo exacto de hojas y celdas de la plantilla oficial del SIAGIE queda encapsulado en
`PlantillaSiagieAdapter` para reemplazarlo sin tocar `reportes/service.py` al recibir el archivo real.
"""

import io
import zipfile
from collections.abc import Iterable
from dataclasses import dataclass
from xml.sax.saxutils import escape


@dataclass(frozen=True)
class FilaEstudianteExcel:
    """Fila normalizada de exportación cualitativa CNEB (sin notas numéricas)."""

    codigo_siagie: str
    estudiante: str
    area: str
    competencia: str
    nivel: str
    conclusion: str = ""


def _construir_xlsx_ooxml(nombre_hoja: str, encabezados: list[str], filas: list[list[str]]) -> bytes:
    """Genera un archivo OOXML .xlsx válido estándar como respaldo si openpyxl no está instalado."""
    todas = [encabezados, *filas]
    xml_filas: list[str] = []
    for idx_fila, fila in enumerate(todas, start=1):
        celdas = []
        for idx_col, valor in enumerate(fila):
            col_letra = chr(ord("A") + idx_col)
            celdas.append(f'<c r="{col_letra}{idx_fila}" t="inlineStr"><is><t>{escape(str(valor))}</t></is></c>')
        xml_filas.append(f'<row r="{idx_fila}">{"".join(celdas)}</row>')

    sheet_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<sheetData>{"".join(xml_filas)}</sheetData>'
        "</worksheet>"
    )
    hoja_segura = escape(nombre_hoja[:31] or "SIAGIE")
    workbook_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f'<sheets><sheet name="{hoja_segura}" sheetId="1" r:id="rId1"/></sheets>'
        "</workbook>"
    )
    rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="xl/workbook.xml"/>'
        "</Relationships>"
    )
    wb_rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
        'Target="worksheets/sheet1.xml"/>'
        "</Relationships>"
    )
    content_types_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        "</Types>"
    )

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types_xml)
        zf.writestr("_rels/.rels", rels_xml)
        zf.writestr("xl/workbook.xml", workbook_xml)
        zf.writestr("xl/_rels/workbook.xml.rels", wb_rels_xml)
        zf.writestr("xl/worksheets/sheet1.xml", sheet_xml)
    return buffer.getvalue()


class PlantillaSiagieAdapter:
    """Adapter desacoplado de la plantilla SIAGIE (bloqueo contractual RC06)."""

    def generar(self, *, titulo_hoja: str, seccion: str, trimestre: str, filas: Iterable[FilaEstudianteExcel]) -> bytes:
        encabezados = [
            "Sección",
            "Trimestre",
            "Código SIAGIE",
            "Estudiante",
            "Área",
            "Competencia",
            "Nivel",
            "Conclusión",
        ]
        datos_filas = [
            [seccion, trimestre, f.codigo_siagie, f.estudiante, f.area, f.competencia, f.nivel, f.conclusion]
            for f in filas
        ]
        try:
            from openpyxl import Workbook  # type: ignore[import-untyped]

            wb = Workbook()
            ws = wb.active
            ws.title = titulo_hoja[:31] or "SIAGIE"
            ws.append(encabezados)
            for fila in datos_filas:
                ws.append(fila)
            salida = io.BytesIO()
            wb.save(salida)
            return salida.getvalue()
        except Exception:
            return _construir_xlsx_ooxml(titulo_hoja, encabezados, datos_filas)


_adapter_defecto = PlantillaSiagieAdapter()


def generar_excel_siagie(*, seccion: str, trimestre: str, filas: Iterable[FilaEstudianteExcel]) -> bytes:
    """Genera el archivo `.xlsx` de exportación SIAGIE (plantilla de desarrollo aislada por RC06)."""
    return _adapter_defecto.generar(titulo_hoja="SIAGIE", seccion=seccion, trimestre=trimestre, filas=filas)


def generar_acta_excel(*, seccion: str, trimestre: str, filas: Iterable[FilaEstudianteExcel]) -> bytes:
    """Genera el archivo `.xlsx` de acta preliminar por sección (RF16)."""
    return _adapter_defecto.generar(titulo_hoja="ActaPreliminar", seccion=seccion, trimestre=trimestre, filas=filas)
