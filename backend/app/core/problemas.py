"""Tipos de problema (RFC 9457) compartidos entre módulos, sin dependencia de FastAPI."""

BASE_TIPO_PROBLEMA = "https://portal.mariscal.edu.pe/problemas"

TIPO_SIN_ANIO_LECTIVO = f"{BASE_TIPO_PROBLEMA}/sin-anio-lectivo"
"""Falta el año lectivo vigente: la interfaz ofrece abrirlo en lugar de mostrar un error."""
