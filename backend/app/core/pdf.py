"""Adaptador de renderizado HTML/CSS a PDF con WeasyPrint (RF15, RF16, ADR-002)."""

import html
from dataclasses import dataclass


@dataclass(frozen=True)
class DatosLibretaPdf:
    """Datos estructurados para renderizar el Informe de Progreso trimestral (RF15)."""

    institucion: str
    estudiante_nombre: str
    codigo_siagie: str
    grado_seccion: str
    trimestre_nombre: str
    areas: tuple[tuple[str, str, str, str], ...]  # (area, competencia, nivel, conclusion)
    transversales: tuple[tuple[str, str], ...] = ()
    asistencia_resumen: str = ""
    situacion_final: str | None = None


def _pdf_minimo_valido(titulo: str, lineas: list[str]) -> bytes:
    """Genera un PDF 1.4 válido como respaldo cuando WeasyPrint/Pango no están instalados en local."""
    limpias = [titulo] + lineas[:40]
    contenido_texto = []
    y = 780
    for linea in limpias:
        segura = (
            linea.encode("latin-1", errors="replace")
            .decode("latin-1")
            .replace("\\", "\\\\")
            .replace("(", "\\(")
            .replace(")", "\\)")
        )
        contenido_texto.append(f"BT /F1 10 Tf 40 {y} Td ({segura}) Tj ET")
        y -= 16
    stream = "\n".join(contenido_texto).encode("latin-1")

    objetos = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >> endobj\n",
        b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
        f"5 0 obj << /Length {len(stream)} >> stream\n".encode("ascii") + stream + b"\nendstream endobj\n",
    ]

    salida = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objetos:
        offsets.append(len(salida))
        salida.extend(obj)
    xref_pos = len(salida)
    salida.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets[1:]:
        salida.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    salida.extend(
        f"trailer << /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return bytes(salida)


def _renderizar_html_a_pdf(documento_html: str, *, titulo_respaldo: str, lineas_respaldo: list[str]) -> bytes:
    try:
        from weasyprint import HTML  # type: ignore[import-untyped]

        return HTML(string=documento_html).write_pdf()
    except Exception:
        return _pdf_minimo_valido(titulo_respaldo, lineas_respaldo)


def renderizar_libreta_pdf(datos: DatosLibretaPdf) -> bytes:
    """Renderiza el Informe de Progreso escolar (libreta trimestral) a bytes PDF."""
    filas_html = "".join(
        f"<tr><td>{html.escape(a)}</td><td>{html.escape(c)}</td><td>{html.escape(n)}</td><td>{html.escape(con)}</td></tr>"
        for a, c, n, con in datos.areas
    )
    trans_html = "".join(
        f"<li>{html.escape(nom)}: <strong>{html.escape(niv)}</strong></li>" for nom, niv in datos.transversales
    )
    situacion_html = (
        f"<p><strong>Situación final anual:</strong> {html.escape(datos.situacion_final)}</p>"
        if datos.situacion_final
        else ""
    )
    documento = (
        "<!doctype html><html lang='es'><head><meta charset='utf-8'><style>"
        "body{font-family:sans-serif;font-size:11px;color:#111}table{width:100%;border-collapse:collapse}"
        "th,td{border:1px solid #ccc;padding:4px;text-align:left}</style></head><body>"
        f"<h1>{html.escape(datos.institucion)}</h1>"
        f"<h2>Informe de Progreso · {html.escape(datos.trimestre_nombre)}</h2>"
        f"<p>Estudiante: {html.escape(datos.estudiante_nombre)} ({html.escape(datos.codigo_siagie)})"
        f" · {html.escape(datos.grado_seccion)}</p>"
        "<table><thead><tr><th>Área</th><th>Competencia</th><th>Nivel</th><th>Conclusión</th></tr></thead>"
        f"<tbody>{filas_html}</tbody></table>"
        f"<ul>{trans_html}</ul>"
        f"<p>Asistencia: {html.escape(datos.asistencia_resumen)}</p>"
        f"{situacion_html}"
        "</body></html>"
    )
    lineas = [
        f"Informe de Progreso - {datos.trimestre_nombre}",
        f"Estudiante: {datos.estudiante_nombre} | SIAGIE: {datos.codigo_siagie} | {datos.grado_seccion}",
        *[f"{a} | {c}: {n}" for a, c, n, _ in datos.areas],
        f"Asistencia: {datos.asistencia_resumen}",
    ]
    if datos.situacion_final:
        lineas.append(f"Situacion final: {datos.situacion_final}")
    return _renderizar_html_a_pdf(documento, titulo_respaldo=datos.institucion, lineas_respaldo=lineas)


def renderizar_acta_pdf(
    *,
    institucion: str,
    seccion: str,
    trimestre: str,
    filas: tuple[tuple[str, str, str, str], ...],
) -> bytes:
    """Renderiza el Acta preliminar por sección con nota aclaratoria de Acta Oficial SIAGIE (RF16)."""
    filas_html = "".join(
        f"<tr><td>{html.escape(cod)}</td><td>{html.escape(est)}</td><td>{html.escape(area)}</td><td>{html.escape(niv)}</td></tr>"
        for cod, est, area, niv in filas
    )
    documento = (
        "<!doctype html><html lang='es'><head><meta charset='utf-8'></head><body>"
        f"<h1>{html.escape(institucion)}</h1>"
        f"<h2>Acta preliminar de evaluación · {html.escape(seccion)} · {html.escape(trimestre)}</h2>"
        "<p><em>Documento preliminar de uso interno. El Acta Oficial consolidada se emite desde SIAGIE.</em></p>"
        "<table><thead><tr><th>Código SIAGIE</th><th>Estudiante</th><th>Área</th><th>Nivel</th></tr></thead>"
        f"<tbody>{filas_html}</tbody></table>"
        "</body></html>"
    )
    lineas = [
        f"Acta preliminar - {seccion} - {trimestre}",
        "Documento preliminar interno (Acta Oficial se emite en SIAGIE).",
        *[f"{cod} | {est} | {area}: {niv}" for cod, est, area, niv in filas],
    ]
    return _renderizar_html_a_pdf(documento, titulo_respaldo=institucion, lineas_respaldo=lineas)
