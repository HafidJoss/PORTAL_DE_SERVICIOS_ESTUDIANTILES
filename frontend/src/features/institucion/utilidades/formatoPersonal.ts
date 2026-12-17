import type { PersonalDisponibleOut } from "../../../api/generated/model";

/** Cuenta cuántas veces aparece cada nombre completo para detectar homónimos. */
export function contarHomonimos(personal: ReadonlyArray<PersonalDisponibleOut>): Map<string, number> {
  const conteo = new Map<string, number>();
  for (const item of personal) {
    const clave = item.nombre.trim().toLowerCase();
    conteo.set(clave, (conteo.get(clave) ?? 0) + 1);
  }
  return conteo;
}

/** Formatea una opción de `<select>` de personal distinguiendo homónimos por DNI enmascarado y estado pendiente. */
export function formatearOpcionPersonal(
  item: PersonalDisponibleOut,
  conteoHomonimos: Map<string, number>,
): string {
  const clave = item.nombre.trim().toLowerCase();
  const esHomonimo = (conteoHomonimos.get(clave) ?? 0) > 1;
  const partes = [item.nombre];
  if (esHomonimo && item.documento_enmascarado) {
    partes.push(`(${item.documento_enmascarado})`);
  }
  if (item.estado === "pendiente") {
    partes.push("· Pendiente de activación");
  }
  return partes.join(" ");
}
