/**
 * Genera una sigla corta apta para badges circulares a partir del nombre legible de la sección
 * (por ejemplo, "3.° B" -> "3B", "1.° P" -> "1P"), evitando mostrar UUIDs internos.
 */
export function obtenerSiglaSeccion(nombre: string): string {
  const limpio = nombre.trim();
  const coincidencia = /^(\d+)\s*[.°º]*\s*([A-Za-zÁÉÍÓÚÑáéíóúñ]+)/.exec(limpio);
  if (coincidencia) {
    return `${coincidencia[1]}${coincidencia[2][0]}`.toUpperCase();
  }
  const alfanumerico = limpio.replace(/[^A-Za-z0-9ÁÉÍÓÚÑáéíóúñ]/g, "");
  if (alfanumerico.length > 0) {
    return alfanumerico.slice(0, 3).toUpperCase();
  }
  return "SEC";
}

/**
 * Pluraliza correctamente el conteo de estudiantes de una sección.
 */
export function formatearCantidadEstudiantes(total: number): string {
  return `${total} ${total === 1 ? "estudiante" : "estudiantes"}`;
}
