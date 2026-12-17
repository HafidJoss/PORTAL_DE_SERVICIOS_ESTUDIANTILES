// Spec: institucion · Requirement: Disponibilidad y alertas del personal asignable (RF03, RF14, HU08, AC04)
import { describe, expect, it } from "vitest";

import type { PersonalDisponibleOut } from "../../../api/generated/model";
import { contarHomonimos, formatearOpcionPersonal } from "../utilidades/formatoPersonal";

function persona(datos: Partial<PersonalDisponibleOut> & { id: string; nombre: string }): PersonalDisponibleOut {
  return { estado: "activa", documento_enmascarado: "", ...datos };
}

describe("formatoPersonal", () => {
  it("cuenta homónimos sin distinguir mayúsculas ni espacios", () => {
    const conteo = contarHomonimos([
      persona({ id: "1", nombre: "Rosa Quispe" }),
      persona({ id: "2", nombre: " rosa quispe " }),
      persona({ id: "3", nombre: "Juan Pérez" }),
    ]);
    expect(conteo.get("rosa quispe")).toBe(2);
    expect(conteo.get("juan pérez")).toBe(1);
  });

  it("muestra solo el nombre cuando no hay homónimos ni pendiente", () => {
    const item = persona({ id: "3", nombre: "Juan Pérez", documento_enmascarado: "****5678" });
    expect(formatearOpcionPersonal(item, contarHomonimos([item]))).toBe("Juan Pérez");
  });

  it("distingue homónimos con el DNI enmascarado y marca la cuenta pendiente", () => {
    const a = persona({ id: "1", nombre: "Rosa Quispe", documento_enmascarado: "****1234" });
    const b = persona({ id: "2", nombre: "Rosa Quispe", documento_enmascarado: "****9876", estado: "pendiente" });
    const conteo = contarHomonimos([a, b]);
    expect(formatearOpcionPersonal(a, conteo)).toBe("Rosa Quispe (****1234)");
    expect(formatearOpcionPersonal(b, conteo)).toBe("Rosa Quispe (****9876) · Pendiente de activación");
  });

  it("no agrega paréntesis a un homónimo sin DNI enmascarado", () => {
    const a = persona({ id: "1", nombre: "Rosa Quispe" });
    const b = persona({ id: "2", nombre: "Rosa Quispe" });
    expect(formatearOpcionPersonal(a, contarHomonimos([a, b]))).toBe("Rosa Quispe");
  });
});
